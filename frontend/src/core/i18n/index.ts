import i18n from 'i18next'
import LanguageDetector from 'i18next-browser-languagedetector'
import { initReactI18next } from 'react-i18next'
import vi from './locales/vi'
import en from './locales/en'
import zh from './locales/zh'

// No flag emoji: Windows renders them as plain letters, so the UI shows a code badge instead.
export const languages = [
  { code: 'vi', label: 'Tiếng Việt' },
  { code: 'en', label: 'English' },
  { code: 'zh', label: '中文' },
] as const

export type LanguageCode = (typeof languages)[number]['code']
export type Localized<T> = Record<LanguageCode, T>
export const coreMessages = { vi, en, zh }

/** Core strings at the root, each feature module's strings under its id (`t('accounts.title')`). */
export function initI18n(moduleMessages: Record<string, Localized<object>>) {
  const resources = Object.fromEntries(
    languages.map(({ code }) => [
      code,
      {
        translation: {
          ...coreMessages[code],
          ...Object.fromEntries(Object.entries(moduleMessages).map(([id, m]) => [id, m[code]])),
        },
      },
    ]),
  )

  void i18n
    .use(LanguageDetector)
    .use(initReactI18next)
    .init({
      resources,
      fallbackLng: 'vi',
      supportedLngs: languages.map((l) => l.code),
      // Only honour an explicit choice; first launch is always Vietnamese.
      detection: { order: ['localStorage'], lookupLocalStorage: 'xenmeta.lang', caches: ['localStorage'] },
      interpolation: { escapeValue: false }, // React already escapes
    })

  i18n.on('languageChanged', (lng) => (document.documentElement.lang = lng))
  document.documentElement.lang = i18n.resolvedLanguage ?? 'vi'
  return i18n
}

export { localeOf } from '@/shared/lib/locale'
export default i18n
