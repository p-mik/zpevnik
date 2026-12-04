import { useMemo } from 'react'
import { useApiResource } from '../hooks/useApiResource'
import { indexVSetlistu, sousedeVSetlistu } from '../utils/setlist'

const PRAZDNY = { aktivni: false, ceka: false, hlaska: null, predchozi: null, dalsi: null }

// Setlist, ve kterém čtečka/stage zrovna hraje (`?s=&i=`).
//  - `ceka`: v URL setlist je, ale ještě se nenačetl — nenabízet navigaci
//    podle zpěvníku, ať se neodskočí mimo pořadí
//  - `aktivni`: hraje se podle něj
//  - `hlaska`: setlist zmizel / píseň v něm není → jede se bez setlistu
export function useSetlist(setlistId, pisenId, i) {
  const { data, error } = useApiResource(setlistId ? `/api/setlisty/${setlistId}/` : null)

  return useMemo(() => {
    if (!setlistId) return PRAZDNY
    if (error) {
      return {
        ...PRAZDNY,
        hlaska:
          error.status === 404
            ? 'Setlist už neexistuje, listuješ podle zpěvníku.'
            : 'Setlist se nepodařilo načíst, listuješ podle zpěvníku.',
      }
    }
    if (!data || String(data.id) !== String(setlistId)) return { ...PRAZDNY, ceka: true }
    const index = indexVSetlistu(data.polozky, pisenId, i)
    if (index === -1) {
      return { ...PRAZDNY, hlaska: `Píseň už v setlistu „${data.nazev}“ není, listuješ podle zpěvníku.` }
    }
    return {
      ...PRAZDNY,
      aktivni: true,
      setlist: data,
      index,
      pozice: `${index + 1} / ${data.polozky.length}`,
      ...sousedeVSetlistu(data.polozky, index),
    }
  }, [setlistId, data, error, pisenId, i])
}
