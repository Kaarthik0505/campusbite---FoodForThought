'use client'

import { useEffect } from 'react'
import { Html5QrcodeScanner } from 'html5-qrcode'

type QrPickupScannerProps = {
  onScan: (orderId: string, qrToken: string) => void
}

export function QrPickupScanner({ onScan }: QrPickupScannerProps) {
  useEffect(() => {
    const scanner = new Html5QrcodeScanner(
      'qr-pickup-reader',
      { fps: 10, qrbox: { width: 220, height: 220 } },
      false,
    )

    scanner.render(
      (decodedText) => {
        try {
          const parsed = JSON.parse(decodedText) as {
            order_id?: number | string
            qr_token?: string
          }
          if (parsed.order_id && parsed.qr_token) {
            void scanner.clear()
            onScan(String(parsed.order_id), parsed.qr_token)
          }
        } catch {
          // Ignore non-JSON QR codes
        }
      },
      () => {
        // Ignore per-frame scan misses
      },
    )

    return () => {
      void scanner.clear().catch(() => {})
    }
  }, [onScan])

  return (
    <div className="max-w-sm rounded-xl border border-border bg-card p-3">
      <div id="qr-pickup-reader" />
    </div>
  )
}
