# Nuclio 함수 이미지를 core-pvc 대신 OCI Object Storage 에 저장한다.
# core-pvc 는 CrowdSec 과 LiveSync 만 남고, Registry 는 stateless 가 된다.
resource "oci_objectstorage_bucket" "nuclio_registry" {
  compartment_id = var.compartment_ocid
  namespace      = data.oci_objectstorage_namespace.tenancy.namespace
  name           = "nuclio-registry"
  access_type    = "NoPublicAccess"
  storage_tier   = "Standard"
  versioning     = "Disabled"

  lifecycle {
    prevent_destroy = true
  }
}
