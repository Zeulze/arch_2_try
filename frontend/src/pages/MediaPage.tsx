import { useState } from 'react'
import { ApiError } from '../api/http'
import * as mediaApi from '../api/media'
import { useAuth } from '../state/AuthContext'

export function MediaPage() {
  const { token } = useAuth()
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<string | null>(null)

  return (
    <div className="grid2">
      <div className="card">
        <h2>Upload to MinIO (via media-service)</h2>
        <div className="row">
          <label>File</label>
          <input
            type="file"
            onChange={(e) => {
              setError(null)
              setResult(null)
              setFile(e.target.files?.[0] ?? null)
            }}
          />
        </div>
        <div className="actions">
          <button
            className="primary"
            disabled={busy || !file || !token}
            onClick={async () => {
              if (!token || !file) return
              setBusy(true)
              setError(null)
              setResult(null)
              try {
                const res = await mediaApi.uploadFile(token, file)
                setResult(JSON.stringify(res, null, 2))
              } catch (e) {
                if (e instanceof ApiError) setError(e.bodyText ?? e.message)
                else setError((e as Error).message)
              } finally {
                setBusy(false)
              }
            }}
          >
            {busy ? 'Uploading…' : 'Upload'}
          </button>
        </div>
        {error ? <div className="alert mono">{error}</div> : null}
      </div>

      <div className="card">
        <h2>Result</h2>
        {result ? (
          <pre className="mono" style={{ margin: 0, whiteSpace: 'pre-wrap' }}>
            {result}
          </pre>
        ) : (
          <p className="muted">No upload yet.</p>
        )}
      </div>
    </div>
  )
}

