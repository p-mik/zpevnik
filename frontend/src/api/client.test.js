import { afterEach, expect, test, vi } from 'vitest'
import { fetchBlob, zahodBlob } from './client'

afterEach(() => vi.unstubAllGlobals())

test('fetchBlob vždy revaliduje kopii v mezipaměti prohlížeče', async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, blob: async () => 'pdf' })
  vi.stubGlobal('fetch', fetchMock)

  await fetchBlob('/api/verze-pisni/1/soubor/')

  expect(fetchMock).toHaveBeenCalledWith('/api/verze-pisni/1/soubor/', {
    method: 'GET',
    credentials: 'same-origin',
    cache: 'no-cache',
  })
})

test('zahodBlob vynutí nové stažení téže cesty', async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, blob: async () => 'pdf' })
  vi.stubGlobal('fetch', fetchMock)
  const cesta = '/api/verze-pisni/2/soubor/'

  await fetchBlob(cesta)
  await fetchBlob(cesta)
  expect(fetchMock).toHaveBeenCalledTimes(1)

  zahodBlob(cesta)
  await fetchBlob(cesta)
  expect(fetchMock).toHaveBeenCalledTimes(2)
})
