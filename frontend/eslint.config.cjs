/* global __dirname */
const { defineConfig, globalIgnores } = require('eslint/config');
const expoConfig = require('eslint-config-expo/flat');
const prettierConfig = require('eslint-config-prettier');
const tseslint = require('typescript-eslint');

module.exports = defineConfig([
  globalIgnores([
    'src/generated/**',
    'assets/**',
    'public/**',
    '.local/**',
    '.expo/**',
    'dist/**',
    'reports/**',
    'coverage/**',
    'android/**',
    'ios/**',
  ]),
  expoConfig,
  {
    files: ['**/*.{ts,tsx}'],
    extends: [tseslint.configs.recommendedTypeChecked],
    languageOptions: {
      parserOptions: { projectService: true, tsconfigRootDir: __dirname },
    },
  },
  prettierConfig,
]);
