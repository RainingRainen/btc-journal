"use client"

import { useEffect, useState } from "react"

interface MarketItem {
  symbol: string
  name: string
  price: string
  change: number
  loading: boolean
}

const COINGECKO_ID_MAP: Record<string, string> = {
  BTCUSDT: "bitcoin",
  ETHUSDT: "ethereum",
}

type CoinGeckoResponse = Record<
  string,
  {
    usd?: number
    usd_24h_change?: number
  }
>

export function MacroBoard() {
  const [data, setData] = useState<MarketItem[]>([
    { symbol: "BTCUSDT", name: "Bitcoin", price: "--", change: 0, loading: true },
    { symbol: "QQQ", name: "Nasdaq 100 (QQQ)", price: "--", change: 0, loading: true },
    { symbol: "SPY", name: "S&P 500 (SPY)", price: "--", change: 0, loading: true },
    { symbol: "ETHUSDT", name: "Ethereum", price: "--", change: 0, loading: true },
  ])

  useEffect(() => {
    let cancelled = false

    async function fetchMarketData() {
      let coinGeckoPromise: Promise<CoinGeckoResponse | null> | null = null

      const getCoinGeckoData = () => {
        if (!coinGeckoPromise) {
          coinGeckoPromise = fetch(
            "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum&vs_currencies=usd&include_24hr_change=true"
          )
            .then((res) => (res.ok ? (res.json() as Promise<CoinGeckoResponse>) : null))
            .catch(() => null)
        }
        return coinGeckoPromise
      }

      const stopLoading = (symbol: string) => {
        if (cancelled) return
        setData((prev) =>
          prev.map((item) =>
            item.symbol === symbol ? { ...item, loading: false } : item
          )
        )
      }

      const updateItem = (symbol: string, price: string, change: number) => {
        if (cancelled) return
        setData((prev) =>
          prev.map((item) =>
            item.symbol === symbol
              ? { ...item, price, change, loading: false }
              : item
          )
        )
      }

      // 1. 抓取加密貨幣 (BTC & ETH) - 優先 Binance，失敗時改用 CoinGecko
      const fetchCrypto = async (symbol: string) => {
        try {
          const res = await fetch(
            `https://api.binance.com/api/v3/ticker/24hr?symbol=${symbol}`
          )
          if (res.ok) {
            const cryptoData = await res.json()
            if (cryptoData && cryptoData.lastPrice) {
              updateItem(
                symbol,
                `$${Number(cryptoData.lastPrice).toLocaleString(undefined, {
                  minimumFractionDigits: 2,
                  maximumFractionDigits: 2,
                })}`,
                parseFloat(cryptoData.priceChangePercent || "0")
              )
              return
            }
          }
        } catch (e) {
          console.error(`Binance fetch failed for ${symbol}`, e)
        }

        // Fallback: CoinGecko
        try {
          const cgData = await getCoinGeckoData()
          const coinId = COINGECKO_ID_MAP[symbol]
          const entry = coinId ? cgData?.[coinId] : undefined
          if (entry && typeof entry.usd === "number" && Number.isFinite(entry.usd)) {
            updateItem(
              symbol,
              `$${entry.usd.toLocaleString(undefined, {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2,
              })}`,
              typeof entry.usd_24h_change === "number" && Number.isFinite(entry.usd_24h_change)
                ? entry.usd_24h_change
                : 0
            )
            return
          }
        } catch (e) {
          console.error(`CoinGecko fallback failed for ${symbol}`, e)
        }

        stopLoading(symbol)
      }

      // 2. 抓取美股 ETF (QQQ & SPY) - 透過站內 Edge API Route 避免 CORS 與限流問題
      const fetchStockClosePrice = async (symbol: string) => {
        try {
          const res = await fetch(`/api/quote?symbol=${encodeURIComponent(symbol)}`)
          if (res.ok) {
            const quote = await res.json()
            if (typeof quote?.price === "number" && Number.isFinite(quote.price)) {
              updateItem(
                symbol,
                `$${quote.price.toFixed(2)}`,
                typeof quote.changePercent === "number" && Number.isFinite(quote.changePercent)
                  ? quote.changePercent
                  : 0
              )
              return
            }
          }
        } catch (e) {
          console.error(`Failed to fetch stock quote for ${symbol}`, e)
        }

        stopLoading(symbol)
      }

      await Promise.allSettled([
        fetchCrypto("BTCUSDT"),
        fetchCrypto("ETHUSDT"),
        fetchStockClosePrice("QQQ"),
        fetchStockClosePrice("SPY"),
      ])
    }

    fetchMarketData()
    const interval = setInterval(fetchMarketData, 30000)
    return () => {
      cancelled = true
      clearInterval(interval)
    }
  }, [])

  return (
    <div className="w-full max-w-4xl mx-auto mb-8">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-xs font-bold tracking-wider text-primary uppercase">
          Real-Time Macro & Market Overview
        </h3>
        <span className="text-[10px] text-muted-foreground animate-pulse">
          ● Live Updates (30s)
        </span>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {data.map((item) => {
          const isPositive = item.change >= 0
          return (
            <div
              key={item.symbol}
              className="rounded-xl border border-border/60 bg-card/50 p-4 backdrop-blur-sm shadow-sm transition-all hover:border-primary/50"
            >
              <div className="text-xs font-medium text-muted-foreground mb-1">
                {item.name}
              </div>
              <div className="text-lg font-bold font-mono text-foreground mb-1">
                {item.loading ? (
                  <span className="text-sm text-muted-foreground/50 animate-pulse">Loading...</span>
                ) : (
                  item.price
                )}
              </div>
              {!item.loading && item.price !== "--" && (
                <div
                  className={`text-xs font-semibold font-mono flex items-center gap-1 ${
                    isPositive ? "text-emerald-400" : "text-rose-400"
                  }`}
                >
                  <span>{isPositive ? "▲" : "▼"}</span>
                  <span>
                    {isPositive ? "+" : ""}
                    {item.change.toFixed(2)}%
                  </span>
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
