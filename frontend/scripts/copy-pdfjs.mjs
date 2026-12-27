// PDF.js braucht Schriften, Zeichentabellen und WebAssembly. Alles wird selbst ausgeliefert.
import { cpSync, rmSync } from "node:fs";

const target = new URL("../public/pdfjs/", import.meta.url);
rmSync(target, { recursive: true, force: true });
for (const folder of ["cmaps", "standard_fonts", "wasm"]) {
  cpSync(new URL(`../node_modules/pdfjs-dist/${folder}/`, import.meta.url), new URL(folder, target), {
    recursive: true,
  });
}
