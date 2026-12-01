/** @type {import('next').NextConfig} */
const { withSentryConfig } = require('@sentry/nextjs/config')

const nextConfig = {
  output: 'standalone',
  // Kein X-Powered-By: Next.js (Sicherheitsbericht 01.12.2026, N1)
  poweredByHeader: false,
  typescript: {
    ignoreBuildErrors: false,
  },
  eslint: {
    ignoreDuringBuilds: false,
  },
  
  env: {
    NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8002',
  },
  
  // "Abmahnung pruefen" ist seit 11.09.2026 abgeschaltet (Naehe zur
  // Rechtsdienstleistung, § 2 RDG). Die Seite bleibt im Code; wer einen alten
  // Link aufruft, landet beim Pflichten-Report statt auf einer toten Seite.
  async redirects() {
    return [
      { source: '/abmahnung', destination: '/pflichten-report', permanent: false },
    ];
  },
  
  async rewrites() {
    return [
      {
        source: '/api/:path((?!auth/).*)',
        destination: `${process.env.NEXT_PUBLIC_API_URL}/:path*`,
      },
    ];
  },
  
  async headers() {
    return [
      {
        source: '/(.*)',
        headers: [
          {
            key: 'X-Frame-Options',
            value: 'DENY',
          },
          {
            key: 'X-Content-Type-Options',
            value: 'nosniff',
          },
          {
            key: 'Referrer-Policy',
            value: 'strict-origin-when-cross-origin',
          },
          {
            key: 'Strict-Transport-Security',
            value: 'max-age=63072000; includeSubDomains; preload',
          },
          {
            key: 'Permissions-Policy',
            value: 'camera=(), microphone=(), geolocation=(), payment=(self), usb=()',
          },
          {
            key: 'Content-Security-Policy',
            value: [
              "default-src 'self'",
              "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://js.stripe.com https://www.googletagmanager.com https://api.complyo.de",
              "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
              "font-src 'self' https://fonts.gstatic.com",
              "img-src 'self' data: blob: https:",
              "connect-src 'self' https://api.complyo.de https://sentry.complyo.de wss:",
              "frame-src https://js.stripe.com",
              "object-src 'none'",
              "base-uri 'self'",
              "form-action 'self'",
            ].join('; '),
          },
        ],
      },
    ];
  },
  
  images: {
    // `domains` ist seit Next 15 veraltet; remotePatterns erlaubt nur https.
    remotePatterns: [
      { protocol: 'https', hostname: 'complyo.de' },
      { protocol: 'https', hostname: 'app.complyo.de' },
      { protocol: 'https', hostname: 'api.complyo.de' },
    ],
    unoptimized: process.env.NODE_ENV === 'development',
  },
  
  experimental: {
    optimizePackageImports: ['lucide-react', 'recharts'],
  },
};

module.exports = withSentryConfig(nextConfig, {
  silent: true,
  org: process.env.SENTRY_ORG || 'complyo',
  project: process.env.SENTRY_PROJECT || 'dashboard',
  authToken: process.env.SENTRY_AUTH_TOKEN,
  tunnelRoute: '/monitoring',
  // hideSourceMaps entfiel mit Sentry 9 (Source-Maps werden nach dem Upload
  // ohnehin geloescht), disableLogger heisst seit 10.x so:
  webpack: { treeshake: { removeDebugLogging: true } },
});
