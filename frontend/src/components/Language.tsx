// The colours GitHub uses for these languages, which developers already recognise.
const COLOURS: Record<string, string> = {
  python: '#3572a5', javascript: '#f1e05a', java: '#b07219', sql: '#e38c00', typescript: '#3178c6',
  'c#': '#178600', 'c++': '#f34b7d', go: '#00add8', ruby: '#701516', php: '#4f5d95', r: '#198ce7',
  swift: '#f05138', html: '#e34c26', css: '#663399', 'objective-c': '#438eff', bash: '#89e051',
  kotlin: '#a97bff', c: '#555555', powershell: '#012456', rust: '#dea584',
}

export const languageColour = (name: string) => COLOURS[name] ?? '#8a8a8a'

export function Language({ name }: { name: string }) {
  return <span className="language"><i style={{ background: languageColour(name) }} aria-hidden="true" />{name}</span>
}
