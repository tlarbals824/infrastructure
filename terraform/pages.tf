# 정적 페이지 호스팅 (pages.simproject.kr -> GitHub Pages tlarbals824/pages)
# GitHub Pages Let's Encrypt 인증서 발급과 Fastly CDN 직결을 위해 proxied = false 로 둔다.
resource "cloudflare_record" "pages" {
  zone_id = var.cloudflare_zone_id
  name    = "pages"
  content = "tlarbals824.github.io"
  type    = "CNAME"
  proxied = false
  ttl     = 1
}
