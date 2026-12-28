/**
 * The text of a failed write. A 401 means that the session ended. The form keeps its values, so
 * the owner can log in again in a new tab and then select the same button again.
 */
export function ErrorText({ error, action }: { error: { message: string; status?: number }; action: string }) {
  if (error.status !== 401) return error.message
  return (
    <span>
      Your session ended.{' '}
      <a href="/login" target="_blank" rel="noopener" className="underline underline-offset-2">
        Log in again in a new tab
      </a>
      , then select {action} again.
    </span>
  )
}
