import { ThemeProvider } from 'next-themes'
import type { PropsWithChildren } from 'react'

export function ColorModeProvider({ children }: PropsWithChildren) {
  return (
    <ThemeProvider attribute="class" forcedTheme="dark" enableSystem={false}>
      {children}
    </ThemeProvider>
  )
}
