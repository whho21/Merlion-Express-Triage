"""POD and rate-card photos open through /api/images (issue #61 item 10)."""
from fastapi.testclient import TestClient

from backend.api_service.app import create_app
from backend.api_service.tests.test_api import Provider

IMAGE_REF = 'data/images/proof_of_delivery/POD_v1_20095.jpg'


class ImageEvidence:
    def gather(self, identity, category=None, start_n=1, claims=None, claim_locators=None):
        return {'evidence': [{'key': 'pod', 'title': 'Proof of delivery (POD)', 'status': 'found',
                              'summary': 'Cached POD observations are available.', 'facts': [],
                              'citations': [start_n]}],
                'citations': [{'n': start_n, 'source_id': 'pod:v1:12345', 'type': 'image',
                               'ref': IMAGE_REF, 'locator': 'field:delivered_at',
                               'record_key': {'system_version': 'v1', 'order_id': 12345}}],
                'limitations': [], 'conflicts': [], 'source_versions': {}}


def test_cited_image_serves_and_uncited_refs_are_refused(tmp_path):
    with TestClient(create_app(Provider(), str(tmp_path / 's.db'), evidence_service=ImageEvidence())) as client:
        result = client.post('/api/complaints', json={'email_text': 'order V1-12345'}).json()
        sid = result['session_id']
        assert any(c['type'] == 'image' for c in result['citations'])
        response = client.get('/api/images/' + IMAGE_REF, params={'session_id': sid})
        assert response.status_code == 200
        assert response.headers['content-type'] == 'image/jpeg'
        assert len(response.content) > 0
        # [guard] only the cited image, only inside data/, only as an image.
        uncited = client.get('/api/images/data/images/proof_of_delivery/POD_v1_20135.jpg',
                             params={'session_id': sid})
        assert uncited.status_code == 404
        traversal = client.get('/api/images/data/../backend/api_service/app.py', params={'session_id': sid})
        assert traversal.status_code == 404
        missing_session = client.get('/api/images/' + IMAGE_REF, params={'session_id': 'sess-zzzzzzzzzz'})
        assert missing_session.status_code == 404


def test_route_requires_an_image_suffix(tmp_path):
    with TestClient(create_app(Provider(), str(tmp_path / 's.db'), evidence_service=ImageEvidence())) as client:
        result = client.post('/api/complaints', json={'email_text': 'order V1-12345'}).json()
        response = client.get('/api/images/data/images/proof_of_delivery/', params={'session_id': result['session_id']})
        assert response.status_code == 404
