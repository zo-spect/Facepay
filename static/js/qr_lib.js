/* Pure-JS Offline QR Code Matrix Generator (Byte Mode, ECC-L, Versions 1..10) for FacePay */
(function () {
  const EXP = new Uint8Array(512);
  const LOG = new Uint8Array(256);
  let x = 1;
  for (let i = 0; i < 255; i++) {
    EXP[i] = x;
    EXP[i + 255] = x;
    LOG[x] = i;
    x <<= 1;
    if (x & 0x100) x ^= 0x11d;
  }

  function gfMul(a, b) {
    if (a === 0 || b === 0) return 0;
    return EXP[LOG[a] + LOG[b]];
  }

  function rsGenerator(degree) {
    let poly = [1];
    for (let i = 0; i < degree; i++) {
      const next = new Array(poly.length + 1).fill(0);
      for (let j = 0; j < poly.length; j++) {
        next[j] ^= poly[j];
        next[j + 1] ^= gfMul(poly[j], EXP[i]);
      }
      poly = next;
    }
    return poly;
  }

  function rsCompute(data, ecCount) {
    const gen = rsGenerator(ecCount);
    const buf = new Uint8Array(data.length + ecCount);
    buf.set(data);
    for (let i = 0; i < data.length; i++) {
      const coef = buf[i];
      if (coef !== 0) {
        for (let j = 0; j < gen.length; j++) {
          buf[i + j] ^= gfMul(gen[j], coef);
        }
      }
    }
    return buf.slice(data.length);
  }

  // [version, dataCodewords, ecPerBlock, numBlocksGroup1, alignmentPositions]
  const VERSIONS = [
    null,
    { size: 21, data: 19, ec: 7, blocks: 1, align: [] },
    { size: 25, data: 34, ec: 10, blocks: 1, align: [6, 18] },
    { size: 29, data: 55, ec: 15, blocks: 1, align: [6, 22] },
    { size: 33, data: 80, ec: 20, blocks: 1, align: [6, 26] },
    { size: 37, data: 108, ec: 26, blocks: 1, align: [6, 30] },
    { size: 41, data: 136, ec: 18, blocks: 2, align: [6, 34] },
    { size: 45, data: 156, ec: 20, blocks: 2, align: [6, 22, 38] },
    { size: 49, data: 194, ec: 24, blocks: 2, align: [6, 24, 42] },
    { size: 53, data: 232, ec: 30, blocks: 2, align: [6, 26, 46] },
    { size: 57, data: 274, ec: 18, blocks: 4, align: [6, 28, 50] },
  ];

  function encodeData(text) {
    const bytes = new TextEncoder().encode(text);
    let verIdx = 1;
    while (verIdx < VERSIONS.length) {
      const capBits = VERSIONS[verIdx].data * 8;
      const headerBits = verIdx <= 9 ? 12 : 20;
      if (headerBits + bytes.length * 8 <= capBits) break;
      verIdx++;
    }
    if (verIdx >= VERSIONS.length) {
      throw new Error("QR payload too long.");
    }
    const spec = VERSIONS[verIdx];
    const bits = [];
    const pushBits = (val, len) => {
      for (let i = len - 1; i >= 0; i--) bits.push((val >> i) & 1);
    };
    pushBits(0b0100, 4); // Byte mode
    pushBits(bytes.length, verIdx <= 9 ? 8 : 16);
    bytes.forEach((b) => pushBits(b, 8));
    const maxBits = spec.data * 8;
    for (let i = 0; i < 4 && bits.length < maxBits; i++) bits.push(0);
    while (bits.length % 8 !== 0) bits.push(0);
    const padBytes = [0xec, 0x11];
    let p = 0;
    while (bits.length < maxBits) {
      pushBits(padBytes[p % 2], 8);
      p++;
    }

    const codewords = new Uint8Array(spec.data);
    for (let i = 0; i < spec.data; i++) {
      let b = 0;
      for (let bit = 0; bit < 8; bit++) b = (b << 1) | bits[i * 8 + bit];
      codewords[i] = b;
    }

    // Split evenly into blocks and interleave
    const bCount = spec.blocks;
    const baseLen = Math.floor(spec.data / bCount);
    const extra = spec.data % bCount;
    const dataBlocks = [];
    const ecBlocks = [];
    let offset = 0;
    for (let b = 0; b < bCount; b++) {
      const len = baseLen + (b >= bCount - extra ? 1 : 0);
      const slice = codewords.slice(offset, offset + len);
      offset += len;
      dataBlocks.push(slice);
      ecBlocks.push(rsCompute(slice, spec.ec));
    }

    const finalBytes = [];
    const maxD = baseLen + (extra > 0 ? 1 : 0);
    for (let i = 0; i < maxD; i++) {
      for (let b = 0; b < bCount; b++) {
        if (i < dataBlocks[b].length) finalBytes.push(dataBlocks[b][i]);
      }
    }
    for (let i = 0; i < spec.ec; i++) {
      for (let b = 0; b < bCount; b++) finalBytes.push(ecBlocks[b][i]);
    }
    return { ver: verIdx, spec, finalBytes };
  }

  function buildMatrix(text) {
    const { ver, spec, finalBytes } = encodeData(text);
    const N = spec.size;
    const grid = Array.from({ length: N }, () => new Int8Array(N).fill(-1));
    const fixed = Array.from({ length: N }, () => new Uint8Array(N));

    function setMod(r, c, val, isFixed = true) {
      if (r < 0 || c < 0 || r >= N || c >= N) return;
      grid[r][c] = val ? 1 : 0;
      if (isFixed) fixed[r][c] = 1;
    }

    function placeFinder(r0, c0) {
      for (let dr = -1; dr <= 7; dr++) {
        for (let dc = -1; dc <= 7; dc++) {
          const r = r0 + dr;
          const c = c0 + dc;
          if (r < 0 || c < 0 || r >= N || c >= N) continue;
          const inOuter = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6;
          const onBorder = dr === 0 || dr === 6 || dc === 0 || dc === 6;
          const inCenter = dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4;
          setMod(r, c, inOuter && (onBorder || inCenter), true);
        }
      }
    }

    placeFinder(0, 0);
    placeFinder(0, N - 7);
    placeFinder(N - 7, 0);

    // Alignment patterns
    for (const r of spec.align) {
      for (const c of spec.align) {
        if (fixed[r][c]) continue;
        for (let dr = -2; dr <= 2; dr++) {
          for (let dc = -2; dc <= 2; dc++) {
            const onEdge = Math.abs(dr) === 2 || Math.abs(dc) === 2 || (dr === 0 && dc === 0);
            setMod(r + dr, c + dc, onEdge, true);
          }
        }
      }
    }

    // Timing patterns
    for (let i = 8; i < N - 8; i++) {
      if (!fixed[6][i]) setMod(6, i, i % 2 === 0, true);
      if (!fixed[i][6]) setMod(i, 6, i % 2 === 0, true);
    }

    // Dark module & reserve format info strips
    setMod(N - 8, 8, 1, true);
    for (let i = 0; i < 9; i++) {
      if (!fixed[8][i]) setMod(8, i, 0, true);
      if (!fixed[i][8]) setMod(i, 8, 0, true);
    }
    for (let i = 0; i < 8; i++) {
      if (!fixed[8][N - 1 - i]) setMod(8, N - 1 - i, 0, true);
      if (!fixed[N - 1 - i][8]) setMod(N - 1 - i, 8, 0, true);
    }

    // Data bits zigzag + mask 0 ((r + c) % 2 === 0)
    const allBits = [];
    finalBytes.forEach((b) => {
      for (let i = 7; i >= 0; i--) allBits.push((b >> i) & 1);
    });
    let bitIdx = 0;
    let up = true;
    for (let right = N - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      for (let step = 0; step < N; step++) {
        const r = up ? N - 1 - step : step;
        for (let dx = 0; dx < 2; dx++) {
          const c = right - dx;
          if (!fixed[r][c]) {
            const bit = bitIdx < allBits.length ? allBits[bitIdx++] : 0;
            const masked = ((r + c) % 2 === 0) ? bit ^ 1 : bit;
            grid[r][c] = masked;
          }
        }
      }
      up = !up;
    }

    // Format info for ECC-L (01) + Mask 0 (000) -> 15-bit BCH + XOR 0x5412 => 0x77c4 (MSB first)
    const FMT = 0x77c4;
    for (let i = 0; i < 15; i++) {
      const bit = (FMT >> (14 - i)) & 1;
      if (i < 6) grid[8][i] = bit;
      else if (i < 8) grid[8][i + 1] = bit;
      else grid[8][N - 15 + i] = bit;

      if (i < 8) grid[N - 1 - i][8] = bit;
      else if (i < 9) grid[7][8] = bit;
      else grid[14 - i][8] = bit;
    }

    return grid;
  }

  function renderQRCodeSVG(text, sizePx = 220) {
    const grid = buildMatrix(text);
    const N = grid.length;
    const quiet = 3;
    const total = N + quiet * 2;
    let rects = "";
    for (let r = 0; r < N; r++) {
      for (let c = 0; c < N; c++) {
        if (grid[r][c] === 1) {
          rects += `<rect x="${c + quiet}" y="${r + quiet}" width="1" height="1" fill="#04090d"/>`;
        }
      }
    }
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${total} ${total}" width="${sizePx}" height="${sizePx}" shape-rendering="crispEdges" style="background:#ffffff; border-radius:14px; display:block;"><rect width="${total}" height="${total}" fill="#ffffff"/>${rects}</svg>`;
  }

  window.FacePayQR = { renderQRCodeSVG, buildMatrix };
})();
