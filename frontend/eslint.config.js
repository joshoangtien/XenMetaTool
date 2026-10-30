import js from '@eslint/js'
import globals from 'globals'
import tseslint from 'typescript-eslint'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import jsxA11y from 'eslint-plugin-jsx-a11y'

/** Architecture boundaries — see src/core/module.ts. */
const deepModuleImport = {
  group: ['@/modules/*/*'],
  message: "Import another module only through its public API: '@/modules/<id>'.",
}
const upwardImport = (from) => ({
  group: ['@/modules', '@/modules/*', '@/app', '@/app/*'],
  message: `${from}/ is a lower layer: it must not depend on modules/ or app/.`,
})

export default tseslint.config(
  { ignores: ['dist', 'coverage', 'node_modules'] },
  {
    files: ['**/*.{ts,tsx}'],
    extends: [js.configs.recommended, ...tseslint.configs.recommended, jsxA11y.flatConfigs.recommended],
    languageOptions: { ecmaVersion: 2023, globals: globals.browser },
    plugins: { 'react-hooks': reactHooks, 'react-refresh': reactRefresh },
    rules: {
      ...reactHooks.configs.recommended.rules,
      'react-refresh/only-export-components': ['warn', { allowConstantExport: true }],
      '@typescript-eslint/no-unused-vars': ['error', { argsIgnorePattern: '^_', varsIgnorePattern: '^_' }],
      '@typescript-eslint/no-explicit-any': 'error',
      'jsx-a11y/label-has-associated-control': ['error', { controlComponents: ['Checkbox', 'Input', 'Switch'], depth: 3 }],

      // ---- security ----
      'no-eval': 'error',
      'no-implied-eval': 'error',
      'no-new-func': 'error',
      'no-script-url': 'error',
      'no-restricted-syntax': [
        'error',
        { selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']", message: 'Raw HTML is an XSS risk — render text instead.' },
        { selector: "AssignmentExpression[left.property.name=/^(innerHTML|outerHTML)$/]", message: 'Assigning HTML is an XSS risk.' },
        { selector: "CallExpression[callee.property.name='insertAdjacentHTML']", message: 'insertAdjacentHTML is an XSS risk.' },
      ],
      'no-restricted-properties': [
        'error',
        { object: 'localStorage', property: 'setItem', message: 'Never persist secrets in localStorage; use core/ helpers.' },
      ],
    },
  },
  // module boundaries
  {
    files: ['src/**/*.{ts,tsx}'],
    ignores: ['src/app/**'],
    rules: { 'no-restricted-imports': ['error', { patterns: [deepModuleImport] }] },
  },
  { files: ['src/core/**'], rules: { 'no-restricted-imports': ['error', { patterns: [upwardImport('core'), { group: ['@/shared/*', '!@/shared/lib', '!@/shared/lib/*'], message: 'core/ may only use shared/lib.' }] }] } },
  { files: ['src/shared/**'], rules: { 'no-restricted-imports': ['error', { patterns: [upwardImport('shared')] }] } },
  // UI preferences (theme, language, sidebar) are not secrets
  { files: ['src/core/theme.tsx', 'src/app/App.tsx'], rules: { 'no-restricted-properties': 'off' } },
  // shadcn primitives export variants alongside components
  // providers export their hooks; shadcn primitives export variants; manifests export public API
  {
    files: ['src/core/**', 'src/shared/components/ui/**', 'src/modules/*/index.ts'],
    rules: { 'react-refresh/only-export-components': 'off' },
  },
  { files: ['src/**/*.test.{ts,tsx}', 'src/test/**'], rules: { '@typescript-eslint/no-explicit-any': 'off' } },
)
