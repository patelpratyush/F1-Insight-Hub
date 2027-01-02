import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const config = [
  ...nextVitals,
  ...nextTs,
  // three.js objects are mutable by design and are written to every frame, outside React's data flow.
  { files: ["src/three/**"], rules: { "react-hooks/immutability": "off" } },
  {
    files: ["src/**"], ignores: ["src/components/link.tsx"],
    rules: { "no-restricted-imports": ["error", { paths: [{ name: "next/link", message: "Use @/components/link: it loads pages ahead only when a link is pointed at." }] }] },
  },
  { ignores: [".next/**", "node_modules/**", "playwright-report/**", "test-results/**", "next-env.d.ts"] },
];
export default config;
