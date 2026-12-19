import type { NextApiRequest, NextApiResponse } from "next"

export async function GET(req: NextApiRequest, res: NextApiResponse) {
  try {
    res.status(200).json({ status: "ok", timestamp: new Date().toISOString() })
  } catch (error) {
    res.status(500).json({ status: "error", message: error.message })
  }
}

export async function POST(req: NextApiRequest, res: NextApiResponse) {
  try {
    res.status(200).json({ status: "ok" })
  } catch (error) {
    res.status(500).json({ status: "error", message: error.message })
  }
}
