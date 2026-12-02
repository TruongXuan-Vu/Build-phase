import { useMemo } from 'react'
import { AGENT_STEPS, pkg, useStore } from './store'
import { LEAVE_DAY } from '../data/scenario'
import { LEAVE_TEXT } from '../data/scenario'

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

/** Mọi "việc của trợ lý" là kịch bản cố định: không LLM, không backend. */
export function useActions() {
  const { s, d } = useStore()
  return useMemo(() => {
    const wait = (ms: number) => (s.instant ? Promise.resolve() : sleep(ms))
    return {
      async startLeave(text: string = LEAVE_TEXT) {
        if (s.ui === 'agentError') return
        d({ t: 'leave', v: { phase: 'drafting', text, selected: null, day: LEAVE_DAY, off: [], type: 'Nghỉ ốm', reason: 'đi khám bệnh', cert: null, cancelReq: false, returned: null, held: [], pref: {}, makeupAt: {}, prefNote: {}, edited: {}, override: {} } })
        d({ t: 'agent', v: { working: true, steps: AGENT_STEPS, done: 0 } })
        d({ t: 'patch', v: { view: 'leave' } })
        for (let i = 1; i <= AGENT_STEPS.length; i++) {
          await wait(750)
          d({ t: 'agent', v: { done: i } })
        }
        await wait(300)
        d({ t: 'agent', v: { working: false } })
        d({ t: 'leave', v: { phase: 'draft', selected: null } })
      },
      submit() {
        d({ t: 'leave', v: { phase: 'submitted', log: [{ at: '09:12 02/12/2026', text: `Gửi đơn kèm ${pkg(s).length} phương án` }] } })
      },
      commit() {
        if (s.ui === 'conflict') return
        d({ t: 'leave', v: { phase: 'committed', approver: s.role === 'principal' ? 'principal' : 'vice' } })
      },
      reset() {
        d({ t: 'leave', v: { phase: 'idle', text: '', selected: null, edited: {}, override: {} } })
        d({ t: 'agent', v: { working: false, steps: [], done: 0 } })
      },
      say(text: string, reply: string) {
        d({ t: 'say', from: 'user', text })
        setTimeout(() => d({ t: 'say', from: 'agent', text: reply }), s.instant ? 0 : 600)
      },
    }
  }, [s, d])
}
