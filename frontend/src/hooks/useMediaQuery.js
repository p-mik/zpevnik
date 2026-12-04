import { useEffect, useState } from 'react'

export function useMediaQuery(dotaz) {
  const [plati, setPlati] = useState(() => window.matchMedia(dotaz).matches)
  useEffect(() => {
    const mql = window.matchMedia(dotaz)
    const zmena = () => setPlati(mql.matches)
    zmena()
    mql.addEventListener('change', zmena)
    return () => mql.removeEventListener('change', zmena)
  }, [dotaz])
  return plati
}

// „PC“ = práce na písních; pod touhle šířkou (iPad na výšku) se jen hraje.
export const useSirokyDisplej = () => useMediaQuery('(min-width: 1100px)')
