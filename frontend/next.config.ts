import type { NextConfig } from 'next'

const nextConfig: NextConfig = {
  // Proxy /api/* to the FastAPI backend at :8000
  async rewrites() {
    return [
      {
        source: '/api/:path*',
        destination: 'http://localhost:8000/api/:path*',
      },
    ]
  },
}

export default nextConfig
