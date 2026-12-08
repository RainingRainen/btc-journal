import { NextResponse } from "next/server"

export const runtime = "edge"

const ALLOWED_SYMBOLS = new Set(["QQQ", "SPY"])

const FETCH_HEADERS = {
  "User-Agent": "Mozilla/5.0",
  Accept: "application/json",
}

interface QuoteResult {
  symbol: string
  price: number
  changePercent: number
}

async function fetchFromYahoo(symbol: string): Promise<QuoteResult | null> {
  try {
    const res = await fetch(
      `https://query1.finance.yahoo.com/v8/finance/chart/${symbol}?range=1d&interval=1d`,
      { headers: FETCH_HEADERS }
    )
    if (!res.ok) return null

    const json = await res.json()
    const meta = json?.chart?.result?.[0]?.meta
    const price = Number(meta?.regularMarketPrice)
    const prevClose = Number(meta?.chartPreviousClose ?? meta?.previousClose)

    if (!Number.isFinite(price)) return null

    const changePercent =
      Number.isFinite(prevClose) && prevClose > 0
        ? ((price - prevClose) / prevClose) * 100
        : 0

    return { symbol, price, changePercent }
  } catch {
    return null
  }
}

async function fetchFromNasdaq(symbol: string): Promise<QuoteResult | null> {
  try {
    const res = await fetch(
      `https://api.nasdaq.com/api/quote/${symbol}/info?assetclass=etf`,
      { headers: FETCH_HEADERS }
    )
    if (!res.ok) return null

    const json = await res.json()
    const primary = json?.data?.primaryData
    if (!primary?.lastSalePrice) return null

    const price = parseFloat(String(primary.lastSalePrice).replace(/[$,]/g, ""))
    if (!Number.isFinite(price)) return null

    const rawPct = primary.percentageChange
      ? parseFloat(String(primary.percentageChange).replace(/[%,]/g, ""))
      : 0
    const changePercent = Number.isFinite(rawPct) ? rawPct : 0

    return { symbol, price, changePercent }
  } catch {
    return null
  }
}

export async function GET(req: Request) {
  const { searchParams } = new URL(req.url)
  const symbol = (searchParams.get("symbol") || "").trim().toUpperCase()

  if (!ALLOWED_SYMBOLS.has(symbol)) {
    return NextResponse.json(
      { error: "Unsupported symbol. Allowed symbols: QQQ, SPY." },
      { status: 400 }
    )
  }

  const quote = (await fetchFromYahoo(symbol)) ?? (await fetchFromNasdaq(symbol))

  if (!quote) {
    return NextResponse.json(
      { error: `Failed to fetch quote for ${symbol}` },
      { status: 502 }
    )
  }

  return NextResponse.json(quote, {
    headers: {
      "Cache-Control": "public, s-maxage=60, stale-while-revalidate=300",
    },
  })
}
