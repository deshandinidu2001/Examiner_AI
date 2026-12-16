export function sourcePdf(): Buffer {
  const ink = [
    "0.16 0.13 0.3 rg",
    "BT /F1 15 Tf 78 686 Td (1. Which container holds rainwater?) Tj ET",
    "BT /F1 13 Tf 92 659 Td (1. Tank           2. Sieve           3. Basket           4. Net) Tj ET",
    "BT /F1 15 Tf 78 599 Td (2. Which material is transparent?) Tj ET",
    "BT /F1 13 Tf 92 572 Td (1. Wood          2. Brick           3. Steel             4. Glass) Tj ET",
    "0.33 0.22 0.52 rg 35 35 170 210 re f\n",
  ].join("\n");
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> /Contents 5 0 R >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 792 612] /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> /Contents 5 0 R >>",
    `<< /Length ${ink.length} >>\nstream\n${ink}endstream`,
  ];
  let pdf = "%PDF-1.4\n";
  const offsets = objects.map((object, index) => {
    const offset = pdf.length;
    pdf += `${index + 1} 0 obj\n${object}\nendobj\n`;
    return offset;
  });
  const table = pdf.length;
  pdf += "xref\n0 6\n0000000000 65535 f \n";
  for (const offset of offsets) pdf += `${String(offset).padStart(10, "0")} 00000 n \n`;
  pdf += `trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${table}\n%%EOF\n`;
  return Buffer.from(pdf, "ascii");
}
