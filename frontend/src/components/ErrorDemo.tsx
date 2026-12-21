import { useState } from 'react'
import { Link } from 'react-router-dom'

/** `~text~` marks the part that gets the red squiggle. */
const samples = [
  {
    file: 'users.js',
    code: ['const users = [{ id: 1, name: "Dara" }]', 'const user = users.find(u => u.id === 7)', '', 'console.log(~user.name~)'],
    error: "TypeError: Cannot read properties of undefined (reading 'name')",
  },
  {
    file: 'sales.py',
    code: ['import ~pandas~ as pd', '', 'df = pd.read_csv("sales.csv")', 'print(df.head())'],
    error: "ModuleNotFoundError: No module named 'pandas'",
  },
  {
    file: 'report.sql',
    code: ['SELECT customer, COUNT(*)', 'FROM orders', 'WHERE ~COUNT(*)~ > 5', 'GROUP BY customer;'],
    error: 'ERROR 1111 (HY000): Invalid use of group function',
  },
  {
    file: 'terminal',
    code: ['$ git commit -m "fix login"', '$ git push origin ~main~', '', ''],
    error: '! [rejected] main -> main (non-fast-forward)',
  },
]

export function ErrorDemo() {
  const [active, setActive] = useState(0)
  const sample = samples[active]
  return (
    <section className="editor" aria-label="Example errors">
      <div className="editor-files">
        {samples.map((item, index) => (
          <button type="button" key={item.file} aria-pressed={index === active} onClick={() => setActive(index)}>{item.file}</button>
        ))}
      </div>
      <pre><code>{sample.code.map((line, index) => (
        <span className="code-line" key={index}>
          {line.split('~').map((part, position) => position % 2 === 1 ? <u key={position}>{part}</u> : part)}{'\n'}
        </span>
      ))}</code></pre>
      <div className="editor-error">
        <code>{sample.error}</code>
        <Link to={`/search?q=${encodeURIComponent(sample.error)}`}>Search this error</Link>
      </div>
    </section>
  )
}
