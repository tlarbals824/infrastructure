# 정적 페이지 호스팅 (pages.simproject.kr -> tlarbals824/pages)
resource "cloudflare_pages_project" "pages" {
  account_id        = var.cloudflare_account_id
  name              = "simproject-pages"
  production_branch = "main"

  source {
    type = "github"
    config {
      owner             = "tlarbals824"
      repo_name         = "pages"
      production_branch = "main"
    }
  }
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
