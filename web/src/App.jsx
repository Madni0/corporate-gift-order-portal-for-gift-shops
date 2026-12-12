import { useEffect, useRef, useState } from 'react'

const SHOP = 'Bluebonnet Gift Co.'
const nice = (d) => new Date(d + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
const money = (n) => '$' + Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

async function api(path, opts = {}) {
  const r = await fetch(path, opts)
  const body = await r.json().catch(() => ({}))
  if (!r.ok) throw body
  return body
}
const post = (path, data) =>
  api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) })

function useHash() {
  const [hash, setHash] = useState(window.location.hash || '#/')
  useEffect(() => {
    const on = () => setHash(window.location.hash || '#/')
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return hash
}

export default function App() {
  const hash = useHash()
  return hash.startsWith('#/dashboard') ? <Dashboard /> : <OrderPage />
}

function Header({ sub, right }) {
  return (
    <div className="top">
      <div className="logo">B</div>
      <div>
        <h1>{SHOP}</h1>
        <div className="sub">{sub}</div>
      </div>
      <div className="right">{right}</div>
    </div>
  )
}

/* ---------------- Company buyer: one order link ---------------- */
function OrderPage() {
  const [cat, setCat] = useState(null)
  const [form, setForm] = useState({ company: '', contact_name: '', contact_email: '' })
  const [giftId, setGiftId] = useState('hill-country')
  const [rows, setRows] = useState([])
  const [delivery, setDelivery] = useState('')
  const [quote, setQuote] = useState(null)
  const [done, setDone] = useState(null)
  const [err, setErr] = useState('')
  const fileRef = useRef()

  useEffect(() => {
    api('/api/catalog').then((c) => {
      setCat(c)
      const d = new Date(c.earliest_delivery + 'T12:00:00')
      d.setDate(d.getDate() + 2)
      setDelivery(d.toISOString().slice(0, 10))
    })
  }, [])

  useEffect(() => {
    if (!rows.length) return setQuote(null)
    api(`/api/quote?gift_id=${giftId}&count=${rows.length}`, { method: 'POST' }).then(setQuote)
  }, [rows.length, giftId])

  const problems = rows.filter((r) => r.problems.length)

  async function recheck(next) {
    const strip = next.map(({ row, problems, ...r }) => r)
    const res = await post('/api/check', strip)
    setRows(res.rows)
  }

  async function upload(e) {
    const f = e.target.files[0]
    if (!f) return
    const fd = new FormData()
    fd.append('file', f)
    const res = await api('/api/parse-csv', { method: 'POST', body: fd })
    setRows(res.rows)
    e.target.value = ''
  }

  async function reorder() {
    setErr('')
    try {
      const r = await api('/api/reorder?email=' + encodeURIComponent(form.contact_email))
      setGiftId(r.gift_id)
      setForm((f) => ({ ...f, company: r.company, contact_name: r.contact_name }))
      setRows(r.rows)
    } catch {
      setErr('No earlier order found for this email.')
    }
  }

  function edit(i, field, value) {
    const next = rows.map((r, j) => (j === i ? { ...r, [field]: value } : r))
    setRows(next)
    return next
  }

  async function submit() {
    setErr('')
    try {
      const strip = rows.map(({ row, problems, ...r }) => r)
      const res = await post('/api/orders', { ...form, gift_id: giftId, delivery_date: delivery, recipients: strip })
      setDone(res)
    } catch (e) {
      setErr(e?.detail?.error || 'Please check the form.')
    }
  }

  if (!cat) return null
  const gift = cat.gifts.find((g) => g.id === giftId)

  if (done)
    return (
      <div className="wrap">
        <Header sub="Corporate gift orders" right="Fictional demo shop" />
        <div className="card done" data-testid="done">
          <div className="big">Order {done.number} received</div>
          <p>
            {done.quote.count} × {gift.name} · deliver by {delivery} · total {money(done.quote.total)}
          </p>
          <p>{SHOP} has your full recipient list and every gift-tag message. No spreadsheet emails needed.</p>
        </div>
      </div>
    )

  return (
    <div className="wrap">
      <Header sub="Corporate & team gift orders · one link, any number of recipients" right="Fictional demo shop" />

      <div className="card">
        <div className="step">1 · Your company</div>
        <div className="row3">
          {[
            ['company', 'Company'],
            ['contact_name', 'Your name'],
            ['contact_email', 'Email'],
          ].map(([k, l]) => (
            <label className="f" key={k}>
              {l}
              <input data-testid={k} value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
            </label>
          ))}
        </div>
      </div>

      <div className="card">
        <div className="step">2 · Choose the gift</div>
        <div className="gifts">
          {cat.gifts.map((g) => (
            <button key={g.id} data-testid={'gift-' + g.id} className={'gift' + (g.id === giftId ? ' sel' : '')} onClick={() => setGiftId(g.id)}>
              <b>{g.name}</b>
              <div className="p">{money(g.price)}</div>
              <div className="d">{g.desc}</div>
            </button>
          ))}
        </div>
      </div>

      <div className="card">
        <div className="step">3 · Recipients & gift-tag messages</div>
        <div className="actions">
          <button className="btn primary" data-testid="upload" onClick={() => fileRef.current.click()}>
            Upload recipient spreadsheet (CSV)
          </button>
          <button className="btn ghost" data-testid="reorder" onClick={reorder}>
            Reorder last year's list
          </button>
          <input ref={fileRef} type="file" accept=".csv,text/csv" hidden onChange={upload} />
        </div>
        {!rows.length && <div className="hint">Any column names work: Name, Street Address, Zip Code, Gift Message…</div>}
        {rows.length > 0 &&
          (problems.length ? (
            <div className="banner bad" data-testid="banner">
              {rows.length} recipients · {problems.length} {problems.length === 1 ? 'row needs' : 'rows need'} fixing before the shop packs
            </div>
          ) : (
            <div className="banner ok" data-testid="banner">
              All {rows.length} recipients ready to ship ✓
            </div>
          ))}
        {rows.length > 0 && (
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Recipient</th>
                <th>Ship to</th>
                <th>Tag message</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => {
                const bad = r.problems.length > 0
                return [
                  <tr key={'r' + i} className={bad ? 'badrow' : ''} data-testid={'row-' + (i + 1)}>
                    <td className="n">{i + 1}</td>
                    <td>
                      {r.name}
                      <div className="sm">{r.company}</div>
                    </td>
                    <td>
                      {r.address1}
                      <div className="sm">
                        {r.city}, {r.state} {r.zip}
                      </div>
                    </td>
                    <td className="sm" style={{ maxWidth: 190 }}>
                      {r.message}
                    </td>
                    <td>{bad ? <span className="chip bad">Fix</span> : <span className="chip ok">Ready</span>}</td>
                  </tr>,
                  bad && (
                    <tr key={'f' + i} className="fixrow">
                      <td></td>
                      <td colSpan={4}>
                        {r.problems.map((p, k) => (
                          <div className="fix" key={k}>
                            ⚠ {p.msg}
                            {p.fix && (
                              <button className="btn ghost small" data-testid={'applyfix-' + (i + 1)} onClick={() => recheck(edit(i, p.field, p.fix))}>
                                Use {p.fix}
                              </button>
                            )}
                            {!p.fix && p.msg.startsWith('Duplicate') && (
                              <button className="btn ghost small" data-testid={'remove-' + (i + 1)} onClick={() => recheck(rows.filter((_, j) => j !== i))}>
                                Remove duplicate
                              </button>
                            )}
                            {!p.fix && !p.msg.startsWith('Duplicate') && ['zip', 'state', 'city', 'address1', 'name'].includes(p.field) && (
                              <input
                                data-testid={'edit-' + (i + 1)}
                                placeholder={p.field.toUpperCase()}
                                defaultValue={r[p.field]}
                                onBlur={(e) => recheck(edit(i, p.field, e.target.value))}
                                onKeyDown={(e) => e.key === 'Enter' && e.target.blur()}
                              />
                            )}
                          </div>
                        ))}
                      </td>
                    </tr>
                  ),
                ]
              })}
            </tbody>
          </table>
        )}
      </div>

      {quote && (
        <div className="card">
          <div className="step">4 · Delivery & total</div>
          <div className="sum">
            <span>
              {quote.count} × {gift.name} ({money(quote.unit_price)})
            </span>
            <span>{money(quote.subtotal)}</span>
            {quote.discount > 0 && (
              <>
                <span className="disc">Team discount {Math.round(quote.discount_rate * 100)}% (10+ gifts)</span>
                <span className="disc">−{money(quote.discount)}</span>
              </>
            )}
            <span>Shipping to {quote.count} addresses</span>
            <span>{money(quote.shipping)}</span>
            <span className="tot">Total</span>
            <span className="tot" data-testid="total">
              {money(quote.total)}
            </span>
          </div>
          <div className="actions" style={{ marginTop: 12, marginBottom: 0 }}>
            <label className="f" style={{ flex: '0 0 230px' }}>
              Deliver by (earliest {cat.earliest_delivery})
              <input type="date" min={cat.earliest_delivery} value={delivery} onChange={(e) => setDelivery(e.target.value)} />
            </label>
            <button className="btn primary" style={{ marginLeft: 'auto', marginTop: 14 }} data-testid="submit" disabled={problems.length > 0} onClick={submit}>
              {problems.length ? `Fix ${problems.length} rows to continue` : 'Send order to ' + SHOP}
            </button>
          </div>
          {err && <div className="banner bad" style={{ marginTop: 8 }}>{err}</div>}
        </div>
      )}
      {!quote && err && <div className="banner bad">{err}</div>}
      <div className="foot">Open-source demo by Muhammad Madni · all names and addresses are fictional</div>
    </div>
  )
}

/* ---------------- Shop owner: every corporate order in one place ---------------- */
function Dashboard() {
  const [data, setData] = useState(null)
  useEffect(() => {
    let alive = true
    const load = () => api('/api/orders').then((d) => alive && setData(d))
    load()
    const t = setInterval(load, 1000)
    return () => {
      alive = false
      clearInterval(t)
    }
  }, [])
  if (!data) return null
  const fresh = (o) => Date.now() - new Date(o.created_at).getTime() < 120000
  async function setStatus(id, status) {
    await post(`/api/orders/${id}/status`, { status })
  }
  return (
    <div className="wrap">
      <Header sub="Corporate orders dashboard" right="Live · updates every second" />
      <div className="stats">
        <div className="stat">
          <div className="k">Open orders</div>
          <div className="v" data-testid="open-orders">{data.stats.open_orders}</div>
        </div>
        <div className="stat">
          <div className="k">Gifts to pack</div>
          <div className="v" data-testid="gifts-to-pack">{data.stats.gifts_to_pack}</div>
        </div>
        <div className="stat">
          <div className="k">Open order value</div>
          <div className="v">{money(data.stats.open_value)}</div>
        </div>
      </div>
      <div className="card" style={{ padding: '8px 10px' }}>
        <table>
          <thead>
            <tr>
              <th>Order</th>
              <th>Company</th>
              <th>Gifts</th>
              <th>Deliver by</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {data.orders.map((o) => (
              <tr key={o.id} style={o.status === 'shipped' ? { opacity: 0.55 } : null} className={fresh(o) ? 'fresh' : ''} data-testid={'order-' + o.number}>
                <td style={{ whiteSpace: 'nowrap' }}>
                  <b>{o.number}</b>
                  {fresh(o) && <span className="newtag">NEW</span>}
                  <div className="src">via {o.source}</div>
                </td>
                <td>
                  {o.company}
                  <div className="src">{o.contact_name}</div>
                </td>
                <td>
                  <b>{o.recipients} gifts</b>
                  <div className="src">{o.gift}</div>
                  <div className="src">{money(o.quote.total)}</div>
                </td>
                <td style={{ whiteSpace: 'nowrap' }}>{nice(o.delivery_date)}</td>
                <td>
                  <select className="st" value={o.status} onChange={(e) => setStatus(o.id, e.target.value)}>
                    {['new', 'confirmed', 'packed', 'shipped'].map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </select>
                </td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  <a className="lnk" data-testid={'tags-' + o.number} href={`/api/orders/${o.id}/tags`} target="_blank">
                    Gift tags
                  </a>
                  <a className="lnk" href={`/api/orders/${o.id}/shipping.csv`} target="_blank">
                    Shipping CSV
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="foot">Fictional demo data · orders from the order link and from email (n8n) land here</div>
    </div>
  )
}
