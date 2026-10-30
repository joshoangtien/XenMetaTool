import { useEffect, useState, type ReactNode } from 'react'
import { QueryClientProvider } from '@tanstack/react-query'
import { HashRouter } from 'react-router'
import { MotionConfig } from 'motion/react'
import { createQueryClient } from '@/core/query/client'
import { useSession } from '@/core/auth'
import { RealtimeClient, RealtimeProvider } from '@/core/realtime'
import { ThemeProvider } from '@/core/theme'
import { TooltipProvider } from '@/shared/components/ui/tooltip'
import { Toaster } from '@/shared/components/ui/sonner'

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(createQueryClient)
  const [realtime] = useState(() => new RealtimeClient())
  const signedIn = useSession().status === 'authenticated'
  // never show one user's cached data to the next one
  useEffect(() => {
    if (!signedIn) queryClient.clear()
  }, [signedIn, queryClient])

  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <RealtimeProvider client={realtime} enabled={signedIn}>
          {/* honour the OS "reduce motion" setting everywhere */}
          <MotionConfig reducedMotion="user">
            <TooltipProvider delayDuration={200}>
              <HashRouter>{children}</HashRouter>
              <Toaster position="bottom-right" richColors={false} />
            </TooltipProvider>
          </MotionConfig>
        </RealtimeProvider>
      </QueryClientProvider>
    </ThemeProvider>
  )
}
