import "./globals.css"
import type { ReactNode } from "react"

function MyApp({ Component, pageProps }) {
  return <Component {...pageProps} />
}

export default MyApp
