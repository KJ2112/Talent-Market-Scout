const paths = {
  history: "M3 4v6h6 M3 10a9 9 0 1 1 1.3 7 M12 7v5l3 2",
  plus: "M12 5v14 M5 12h14",
  download: "M12 3v12 M7 10l5 5 5-5 M4 15v5h16v-5",
  pin: "M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0 M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  calendar: "M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2 M7 3v4 M17 3v4 M3 10h18",
  chevron: "M6 9l6 6 6-6",
  arrow: "M5 12h14 M13 6l6 6-6 6",
  arrowUp: "M5 19 19 5 M6 5h13v13",
  close: "M6 6l12 12 M6 18 18 6",
  grid: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  layers: "m12 3 10 5-10 5L2 8z M2 12l10 5 10-5 M2 16l10 5 10-5",
  route: "M7 5h11a3.5 3.5 0 0 1 0 7H6a3.5 3.5 0 0 0 0 7h11 M7 5a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M21 19a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  search: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0 M16 16l5 5",
  bag: "M4 7h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V9q0-2 2-2 M8 7V4q0-1 1-1h6q1 0 1 1v3 M2 12q10 5 20 0 M12 13v3",
  wallet: "M19 8V4L5 6a2 2 0 0 0-2 2v11q0 2 2 2h15V9H4 M21 13h-5a2 2 0 0 0 0 4h5z",
  building: "M3 21h18 M5 21V3h10v18 M15 9h5v12 M8 7h1 M11 7h1 M8 11h1 M11 11h1 M8 15h1 M11 15h1",
  pulse: "M2 12h5l3-8 4 16 3-8h5",
  file: "M5 3h9l5 5v13H5z M13 3v6h6 M8 13h8 M8 17h5",
  code: "M7 6l-5 6 5 6 M17 6l5 6-5 6 M14 3l-4 18",
  printer: "M6 9V3h12v6 M6 17H3V9h18v8h-3 M6 14h12v7H6z M17 11h1",
  chart: "M3 21h18 M5 17v-5 M10 17V4 M15 17V7 M20 17v-4",
  sparkle: "M10 3q1 8 8 9-7 1-8 9-1-8-8-9 7-1 8-9 M19 2v6 M16 5h6",
};

export function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", paths[name]);
  svg.append(path);
  return svg;
}

export function decorate(root) {
  for (const item of root.querySelectorAll("[data-icon]")) {
    item.replaceChildren(icon(item.dataset.icon));
  }
}

// A decorative contour field. All report charts use posting data separately.
export function drawTerrain(canvas) {
  const ctx = canvas.getContext("2d");
  const {width, height} = canvas.getBoundingClientRect();
  if (!width || !height) return;
  const ratio = Math.min(2, window.devicePixelRatio || 1);
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  ctx.scale(width * ratio / 850, height * ratio / 220);
  const exponential = (value, spread) => Math.exp(-((value / spread) ** 2));
  function contour(x, depth) {
    const a = 61 * exponential(x - 280 + depth * 130, 106);
    const b = 118 * exponential(x - 557 - depth * 75, 120 + depth * 50);
    const c = 78 * exponential(x - 874 + depth * 137, 115);
    return 168 + 122 * depth - a - b - c + 13 * Math.sin(x / 57 + depth * 5);
  }
  const glow = ctx.createRadialGradient(590, 155, 20, 590, 155, 335);
  glow.addColorStop(0, "#4baf923e");
  glow.addColorStop(1, "#4baf9200");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, 850, 220);
  for (let i = 0; i < 48; i++) {
    for (let j = 0; j < 12; j++) {
      ctx.fillStyle = "#abffec30";
      ctx.fillRect(i * 19, j * 19 + 5, 1.4, 1.4);
    }
  }
  for (let i = -12; i < 55; i++) {
    const depth = i / 50;
    ctx.beginPath();
    for (let x = 0; x <= 852; x += 3) {
      const y = contour(x, depth);
      ctx.lineTo(x, y);
    }
    ctx.lineWidth = i === 0 ? 1.8 : 0.85;
    const alpha = i < 0 ? .22 * (1 + i / 13) : .82 - depth * .53;
    ctx.strokeStyle = "rgba(125, 247, 202," + alpha + ")";
    ctx.stroke();
  }
  for (const [x, depth] of [[275, .16], [415, .53], [555, 0], [702, .32], [797, .15]]) {
    const y = contour(x, depth);
    ctx.setLineDash([3, 4]);
    ctx.strokeStyle = "#c6f9cb75";
    ctx.beginPath();
    ctx.moveTo(x, y - 44);
    ctx.lineTo(x, y + 40);
    ctx.stroke();
    ctx.setLineDash([]);
    for (const [radius, color] of [[13, "#b6ffcc20"], [7, "#b6ffcc56"], [3.6, "#d6ffb0"]]) {
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(x, y, radius, 0, 2 * Math.PI);
      ctx.fill();
    }
  }
}
