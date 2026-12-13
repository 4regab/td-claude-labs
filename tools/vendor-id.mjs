/* Computes the VENDOR_ID line of sw.js from the checksum files of everything under shared/vendor/.
 * Used by tools/vendor.mjs and tools/vendor-codemirror.mjs. A changed vendored file means a fresh service worker cache.
 */
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";

export function updateVendorId(root) {
  const vendor = path.join(root, "shared", "vendor");
  const files = [path.join(vendor, "SHA256SUMS.txt"), path.join(vendor, "codemirror", "SHA256SUMS.txt")].filter(f => fs.existsSync(f));
  const h = crypto.createHash("sha256");
  for (const f of files) h.update(fs.readFileSync(f));
  const id = h.digest("hex").slice(0, 12);
  const swFile = path.join(root, "sw.js");
  fs.writeFileSync(swFile, fs.readFileSync(swFile, "utf8").replace(/const VENDOR_ID = "[^"]*";/, `const VENDOR_ID = "${id}";`));
  return id;
}
