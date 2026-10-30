/* Hình học + xe dùng chung cho route.html, route_hud.html, route_overview.html (hệ thống hành trình v5).
   Bản đồ CÁCH ĐIỆU, tam giác Hà Nội - Kim Bôi - TP. Hòa Bình; mọi template dùng đúng các toạ độ này để hình không lệch nhau. */
(function () {
  var NODES = {
    hn: { x: 0.82, y: 0.22, name: "Hà Nội" },
    kb: { x: 0.46, y: 0.80, name: "Kim Bôi" },
    hb: { x: 0.18, y: 0.30, name: "TP. Hòa Bình" }
  };
  var LEGS = { hn_kb: ["hn", "kb", 74], kb_hb: ["kb", "hb", 36], hb_hn: ["hb", "hn", 73] };
  // sơ đồ nội thành TP. Hòa Bình (focus city), thứ tự đi trong ngày 2
  var CITY = [
    { id: "hotel", name: "Khách sạn", x: 0.50, y: 0.80 },
    { id: "dam", name: "Thủy điện", x: 0.08, y: 0.58 },
    { id: "pho", name: "Phố", x: 0.32, y: 0.14 },
    { id: "messenger", name: "Messenger", x: 0.68, y: 0.14 },
    { id: "hungno", name: "Hưng Nổ", x: 0.92, y: 0.62 }
  ];
  function P(n, box) {
    var pad = box.pad || 0;
    return { x: box.x + pad + n.x * (box.w - 2 * pad), y: box.y + pad + n.y * (box.h - 2 * pad) };
  }
  function f(n) { return (Math.round(n * 10) / 10).toString(); }
  // đường cong bậc 3 của một chặng; bulge theo hướng ra xa trọng tâm tam giác
  function leg(id, box) {
    var L = LEGS[id], a = P(NODES[L[0]], box), b = P(NODES[L[1]], box);
    var cx = (P(NODES.hn, box).x + P(NODES.kb, box).x + P(NODES.hb, box).x) / 3, cy = (P(NODES.hn, box).y + P(NODES.kb, box).y + P(NODES.hb, box).y) / 3;
    var dx = b.x - a.x, dy = b.y - a.y, len = Math.sqrt(dx * dx + dy * dy), nx = -dy / len, ny = dx / len;
    var mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
    if ((mx - cx) * nx + (my - cy) * ny < 0) { nx = -nx; ny = -ny; }
    var k = len * 0.16;
    var c1 = { x: a.x + dx * 0.33 + nx * k, y: a.y + dy * 0.33 + ny * k }, c2 = { x: a.x + dx * 0.67 + nx * k * 0.8, y: a.y + dy * 0.67 + ny * k * 0.8 };
    return { a: a, b: b, c1: c1, c2: c2, km: L[2], from: L[0], to: L[1],
      d: "M" + f(a.x) + "," + f(a.y) + " C" + f(c1.x) + "," + f(c1.y) + " " + f(c2.x) + "," + f(c2.y) + " " + f(b.x) + "," + f(b.y) };
  }
  // đường thẳng cong nhẹ giữa 2 ghim cho HUD (dùng chung ngôn ngữ nét đứt)
  function line(x1, y, x2, bend) {
    var m = (x1 + x2) / 2;
    return "M" + f(x1) + "," + f(y) + " Q" + f(m) + "," + f(y - bend) + " " + f(x2) + "," + f(y);
  }
  // Xe VinFast Limo Green (MPV xanh), nhìn ngang, hướng sang phải; gốc toạ độ dưới giữa bánh xe. id gắn cho nhóm thân để rung nhẹ.
  function car(scale, bodyId) {
    return '<g' + (bodyId ? ' id="' + bodyId + '"' : '') + ' transform="scale(' + (scale || 1) + ')">' +
      '<ellipse cx="0" cy="3" rx="82" ry="9" fill="#14141455"/>' +
      '<path d="M-80,-10 L-80,-34 Q-78,-44 -64,-46 L-34,-50 Q-22,-70 0,-72 L40,-72 Q56,-72 63,-54 L76,-36 Q84,-32 84,-18 L84,-10 Z" fill="#1fbf6a" stroke="#141414" stroke-width="5" stroke-linejoin="round"/>' +
      '<path d="M-80,-24 L84,-24" stroke="#0e8f4d" stroke-width="6"/>' +
      '<path d="M-26,-50 Q-16,-66 2,-66 L18,-66 L18,-46 Z" fill="#cfeef8" stroke="#141414" stroke-width="4" stroke-linejoin="round"/>' +
      '<path d="M24,-66 L42,-66 Q52,-66 57,-52 L60,-46 L24,-46 Z" fill="#cfeef8" stroke="#141414" stroke-width="4" stroke-linejoin="round"/>' +
      '<path d="M-62,-47 L-34,-50 L-22,-46 L-62,-46 Z" fill="#cfeef8" stroke="#141414" stroke-width="4" stroke-linejoin="round"/>' +
      '<rect x="18" y="-66" width="6" height="22" fill="#0e8f4d"/>' +
      '<rect x="-14" y="-78" width="28" height="9" rx="3" fill="#ffd23f" stroke="#141414" stroke-width="3"/>' +
      '<rect x="72" y="-30" width="14" height="9" rx="3" fill="#fff6a8" stroke="#141414" stroke-width="3"/>' +
      '<rect x="-82" y="-32" width="8" height="9" rx="2" fill="#e5342b" stroke="#141414" stroke-width="3"/>' +
      '<circle cx="-48" cy="-8" r="16" fill="#141414"/><circle cx="-48" cy="-8" r="7" fill="#d9d9d9"/>' +
      '<circle cx="50" cy="-8" r="16" fill="#141414"/><circle cx="50" cy="-8" r="7" fill="#d9d9d9"/></g>';
  }
  // icon SVG cho mốc (thay emoji): pin, bát, chìa khoá, trăng
  var ICONS = {
    pin: '<path d="M12 2C7.6 2 4 5.5 4 9.8 4 15.5 12 22 12 22s8-6.5 8-12.2C20 5.5 16.4 2 12 2z" fill="#e5342b" stroke="#141414" stroke-width="2.4"/><circle cx="12" cy="9.5" r="3" fill="#fff"/>',
    bowl: '<path d="M3 11h18c0 5-3.6 8.5-9 8.5S3 16 3 11z" fill="#ffd23f" stroke="#141414" stroke-width="2.4" stroke-linejoin="round"/><path d="M8 3c-1 2 1 3 0 5M13 3c-1 2 1 3 0 5" fill="none" stroke="#141414" stroke-width="2.2" stroke-linecap="round"/>',
    key: '<circle cx="8" cy="12" r="5" fill="#ffd23f" stroke="#141414" stroke-width="2.4"/><path d="M13 12h9M19 12v4M22 12v3" fill="none" stroke="#141414" stroke-width="2.6" stroke-linecap="round"/>',
    moon: '<path d="M18 14.5A8 8 0 0 1 9.5 4 8.5 8.5 0 1 0 20 15.2a8 8 0 0 1-2-.7z" fill="#ffd23f" stroke="#141414" stroke-width="2.2" stroke-linejoin="round"/>',
    flag: '<path d="M5 21V3M5 4h13l-3 4.5 3 4.5H5" fill="#e5342b" stroke="#141414" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>',
    check: '<polyline points="5,12 10,17 19,6" fill="none" stroke="#141414" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>'
  };
  function iconFor(name) {
    var s = (name || "").toLowerCase();
    if (/ng[uủ]|đi ngủ/.test(s)) return "moon";
    if (/ăn|cơm|trưa/.test(s)) return "bowl";
    if (/check/.test(s)) return "key";
    if (/đến|về/.test(s)) return "pin";
    return "flag";
  }
  // xoá emoji khỏi chuỗi (font hệ thống có thể thiếu glyph)
  function noEmoji(s) {
    return (s || "").replace(/[\u{1F000}-\u{1FFFF}\u{2600}-\u{27BF}\u{FE0F}\u{200D}]/gu, "").replace(/\s+/g, " ").trim();
  }
  window.JG = { NODES: NODES, LEGS: LEGS, CITY: CITY, point: P, leg: leg, line: line, car: car, ICONS: ICONS, iconFor: iconFor, noEmoji: noEmoji };
})();
