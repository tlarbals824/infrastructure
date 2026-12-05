# 비공개 정적 페이지 호스팅 (pages.simproject.kr -> Cloudflare Pages Direct Upload + Access)
# 실제 배포는 Private 레포 tlarbals824/pages 의 GitHub Actions(wrangler pages deploy)가 수행한다.
resource "cloudflare_pages_project" "pages" {
  account_id        = var.cloudflare_account_id
  name              = "simproject-pages"
  production_branch = "main"
}

resource "cloudflare_pages_domain" "pages" {
  account_id   = var.cloudflare_account_id
  project_name = cloudflare_pages_project.pages.name
  domain       = "pages.${local.domain_name}"
}

resource "cloudflare_record" "pages" {
  zone_id = var.cloudflare_zone_id
  name    = "pages"
  content = cloudflare_pages_project.pages.subdomain
  type    = "CNAME"
  proxied = true
  ttl     = 1
}

resource "cloudflare_access_application" "pages" {
  zone_id          = var.cloudflare_zone_id
  name             = "pages"
  domain           = "pages.${local.domain_name}"
  type             = "self_hosted"
  session_duration = "24h"
}

resource "cloudflare_access_policy" "pages" {
  application_id = cloudflare_access_application.pages.id
  zone_id        = var.cloudflare_zone_id
  name           = "Personal Access"
  precedence     = "1"
  decision       = "allow"

  include {
    email = var.cloudflare_allowed_emails
  }
}

# 기본 *.pages.dev 주소로 우회 접속하는 것도 동일한 Access 정책으로 차단한다.
resource "cloudflare_access_application" "pages_dev" {
  account_id           = var.cloudflare_account_id
  name                 = "pages-dev"
  domain               = cloudflare_pages_project.pages.subdomain
  type                 = "self_hosted"
  session_duration     = "24h"
  app_launcher_visible = false
}

resource "cloudflare_access_policy" "pages_dev" {
  application_id = cloudflare_access_application.pages_dev.id
  account_id     = var.cloudflare_account_id
  name           = "Personal Access"
  precedence     = "1"
  decision       = "allow"

  include {
    email = var.cloudflare_allowed_emails
  }
}
