// ESLint 9 flat config (the standard Vite + React + TypeScript setup).
import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'
import jsxA11y from 'eslint-plugin-jsx-a11y'

export default tseslint.config(
  { ignores: ['dist', 'coverage', 'node_modules', 'public', 'scripts'] },
  {
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    files: ['**/*.{ts,tsx}'],
    languageOptions: {
      ecmaVersion: 2022,
      globals: globals.browser,
    },
    plugins: {
      'react-hooks': reactHooks,
      'react-refresh': reactRefresh,
      'jsx-a11y': jsxA11y,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      // WCAG 2.1 AA (US ADA Title II, Section 508): the recommended accessibility rules, as errors in the new US privacy screens (below)
      // and as warnings elsewhere until the older pages are cleaned up.
      ...Object.fromEntries(Object.keys(jsxA11y.configs.recommended.rules).map((k) => [k, 'warn'])),
      // Two rules give wrong answers for labels that wrap their input (valid under WCAG 1.3.1 and 4.1.2); the axe tests check labels properly.
      'jsx-a11y/label-has-for': 'off',
      'jsx-a11y/control-has-associated-label': 'off',
      'react-refresh/only-export-components': ['warn', { allowConstantExport: true }],
      // Full-width spaces are part of the Japanese printed forms (学　籍), so they are allowed in page text and templates as well as strings.
      'no-irregular-whitespace': ['error', { skipJSXText: true, skipTemplates: true }],
      // The codebase uses `any` widely for API payloads; flag it without failing the run.
      '@typescript-eslint/no-explicit-any': 'warn',
      '@typescript-eslint/no-unused-vars': ['warn', { argsIgnorePattern: '^_', varsIgnorePattern: '^_' }],
    },
  },
  {
    // New and audited screens must stay clean: any accessibility finding here fails the lint run.
    files: [
      'src/components/privacy/UsPrivacyPanel.tsx', 'src/components/privacy/UsFamilyRights.tsx', 'src/pages/StudentDataPage.tsx', 'src/components/students/ProgramsPanel.tsx', 'src/components/attendance/StateCodes.tsx', 'src/pages/education/quizzes/QuizzesPage.tsx', 'src/pages/portals/student/StudentQuizPage.tsx',
    ],
    rules: { ...Object.fromEntries(Object.keys(jsxA11y.configs.recommended.rules).map((k) => [k, 'error'])), 'jsx-a11y/label-has-for': 'off', 'jsx-a11y/control-has-associated-label': 'off' },
  },
)
