/**
 * The text of a failed write. A 401 means that the session ended. The form keeps its values, so
 * the owner can log in again in a new tab and then select the same button again.
 */
export function ErrorText({ error, action }: { error: { message: string; status?: number }; action: string }) {
  return error.status === 401 ? <SessionEnded action={action} /> : error.message
}

/** The session ended. With an action, the text also says to select that button again. */
export function SessionEnded({ action }: { action?: string }) {
  return (
    <span>
      Your session ended.{' '}
      <a href="/login" target="_blank" rel="noopener" className="underline underline-offset-2">
        Log in again in a new tab
      </a>
      {action ? `, then select ${action} again.` : '.'}
    </span>
  )
}
