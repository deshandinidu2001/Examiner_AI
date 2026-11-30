import { cp, mkdir } from "node:fs/promises";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);
const source = dirname(require.resolve("pdfjs-dist/package.json"));
const target = new URL("../public/pdf-assets/", import.meta.url);

await mkdir(target, { recursive: true });
await Promise.all(["cmaps", "iccs", "standard_fonts", "wasm"].map((name) =>
  cp(join(source, name), new URL(name, target), { recursive: true }),
));
