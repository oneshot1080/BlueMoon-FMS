import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

const FEATURES = ["admin", "auth", "billing", "dashboard", "residence"];

const featureBoundaryConfigs = FEATURES.map((feature) => {
  const forbidden = FEATURES.filter((other) => other !== feature).flatMap((other) => [
    `../${other}`,
    `../${other}/*`,
    `../${other}/**`,
    `**/features/${other}`,
    `**/features/${other}/*`,
    `**/features/${other}/**`,
  ]);
  return {
    files: [`src/features/${feature}/**/*.{ts,tsx}`],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: forbidden,
              message: `Cross-feature import from '${feature}' into another feature slice is forbidden; move shared code to src/shared/.`,
            },
          ],
        },
      ],
    },
  };
});

export default tseslint.config(
  { ignores: ["dist", "node_modules", "src/shared/api/schema.d.ts"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["src/**/*.{ts,tsx}"],
    plugins: {
      "react-hooks": reactHooks,
    },
    rules: {
      "react-hooks/rules-of-hooks": "error",
      "react-hooks/exhaustive-deps": "warn",
      "max-lines": ["warn", { max: 400, skipBlankLines: true, skipComments: true }],
    },
  },
  ...featureBoundaryConfigs,
  {
    files: ["src/shared/**/*.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: ["**/features/**", "../features/*", "../../features/*"],
              message: "src/shared/ must never depend on src/features/.",
            },
          ],
        },
      ],
    },
  },
  {
    files: ["src/features/**/*Page.tsx"],
    rules: {
      "no-restricted-imports": [
        "warn",
        {
          patterns: [
            {
              group: ["**/apiClient"],
              message: "Prefer extracting API calls into a feature hook (use*Data.ts).",
            },
          ],
        },
      ],
    },
  }
);
