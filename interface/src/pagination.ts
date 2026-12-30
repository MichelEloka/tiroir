/** Numéros à montrer : le début, la fin, et les voisins de la page en cours. `null` : des pages sautées. */
export function numeros(page: number, pages: number): (number | null)[] {
  const vus = [...new Set([0, page - 1, page, page + 1, pages - 1])].filter((n) => n >= 0 && n < pages).sort((a, b) => a - b)
  return vus.flatMap((n, i) => {
    const saut = i ? n - vus[i - 1]! : 1
    return saut === 2 ? [n - 1, n] : saut > 2 ? [null, n] : [n]
  })
}
