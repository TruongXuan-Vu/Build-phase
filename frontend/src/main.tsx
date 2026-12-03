import { QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import { queryClient } from './api/queries.ts'
import App from './App'
import { SessionProvider } from './state/session'
import { NoticeProvider } from './ui/Notice'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <SessionProvider>
        <NoticeProvider>
          <App />
        </NoticeProvider>
      </SessionProvider>
    </QueryClientProvider>
  </StrictMode>,
)
