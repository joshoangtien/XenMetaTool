import type { Variants } from 'motion/react'

/** Stagger children in on mount — use with <motion.div variants={item}>. */
export const stagger: Variants = { hidden: {}, show: { transition: { staggerChildren: 0.05 } } }
export const item: Variants = {
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0, transition: { type: 'spring', stiffness: 380, damping: 32 } },
}
