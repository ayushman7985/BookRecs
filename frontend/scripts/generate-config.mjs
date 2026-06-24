import { writeFileSync } from "node:fs";

const api =
  process.env.BOOKRECS_API_URL ||
  process.env.RENDER_API_URL ||
  "";

const contents = `// Auto-generated at build time. Do not edit on Vercel.
window.BOOKRECS_API_URL = ${JSON.stringify(api.replace(/\/$/, ""))};
`;

writeFileSync(new URL("../config.js", import.meta.url), contents);
console.log(
  api
    ? `Wrote config.js with API: ${api}`
    : "Wrote config.js (same-origin API — set BOOKRECS_API_URL on Vercel)"
);
