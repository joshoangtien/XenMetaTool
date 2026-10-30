import i18n from 'i18next'
import LanguageDetector from 'i18next-browser-languagedetector'
import { initReactI18next } from 'react-i18next'
import vi, { type Resources } from './locales/vi'
import en from './locales/en'
import zh from './locales/zh'

// No flag emoji: Windows renders them as plain letters, so the UI shows a code badge instead.
export const languages = [
  { code: 'vi', label: 'Tiếng Việt' },
  { code: 'en', label: 'English' },
  { code: 'zh', label: '中文' },
] as const

export type LanguageCode = (typeof languages)[number]['code']

declare module 'i18next' {
  interface CustomTypeOptions {
    resources: { translation: Resources }
  }
}

i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources: { vi: { translation: vi }, en: { translation: en }, zh: { translation: zh } },
    fallbackLng: 'vi',
    supportedLngs: languages.map((l) => l.code),
    // Only honour an explicit choice; first launch is always Vietnamese.
    detection: { order: ['localStorage'], lookupLocalStorage: 'xenmeta.lang', caches: ['localStorage'] },
    interpolation: { escapeValue: false },
  })

i18n.on('languageChanged', (lng) => (document.documentElement.lang = lng))
document.documentElement.lang = i18n.resolvedLanguage ?? 'vi'

export const localeOf = (lng: string) => ({ vi: 'vi-VN', en: 'en-US', zh: 'zh-CN' })[lng] ?? 'vi-VN'

export default i18n
