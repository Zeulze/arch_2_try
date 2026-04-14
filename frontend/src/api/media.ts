import { apiFetch } from './http'

export type UploadResponse = unknown

export async function uploadFile(token: string, file: File) {
  const fd = new FormData()
  fd.append('file', file)

  // fetch + FormData: браузер сам поставит правильный multipart boundary
  return apiFetch<UploadResponse>('/media/media/upload', {
    method: 'POST',
    expectedStatus: 200,
    token,
    body: fd,
  })
}

