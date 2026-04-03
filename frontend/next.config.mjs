const nextConfig = {
  images: {
    remotePatterns: [
      {
        // Steam CDN for item icons and avatars
        protocol: "https",
        hostname: "**.steamstatic.com",
      },
      {
        protocol: "https",
        hostname: "**.cloudflare.steamstatic.com",
      },
    ],
  },
};

export default nextConfig;
