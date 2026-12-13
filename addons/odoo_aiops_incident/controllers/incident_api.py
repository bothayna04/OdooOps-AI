"""API privee avec token partagé et payload strictement autorise."""
import hmac
import json
import os
from datetime import datetime

from odoo import http
from odoo.http import request
from werkzeug.wrappers import Response


class AIOpsController(http.Controller):
    @http.route('/odooops/incidents', type='http', auth='public', methods=['POST'], csrf=False)
    def receive_incident(self, **_kwargs):
        expected = os.getenv('ODOOOPS_SHARED_TOKEN', '')
        received = request.httprequest.headers.get('X-OdooOps-Token', '')
        if len(expected) < 20 or not hmac.compare_digest(received, expected):
            return Response(json.dumps({'ok': False, 'error': 'unauthorized'}),
                            status=401, content_type='application/json')
        try:
            data = request.httprequest.get_json(force=True)
            key = data['incident_key']
            if not isinstance(key, str) or not (4 <= len(key) <= 80):
                raise ValueError('cle invalide')
            accepted_states = ('new', 'diagnosing', 'remediating', 'resolved', 'manual')
            accepted_severity = ('low', 'medium', 'high', 'critical')
            if data.get('state') not in accepted_states:
                raise ValueError('state invalide')
            if data.get('severity') not in accepted_severity:
                raise ValueError('severity invalide')
            values = {
                'reference': str(data.get('reference', 'AIOPS'))[:60],
                'started_at': datetime.fromisoformat(data['created_at']).strftime('%Y-%m-%d %H:%M:%S'),
                'alertname': str(data.get('alertname', ''))[:100],
                'instance': str(data.get('instance', ''))[:250],
                'severity': data['severity'],
                'state': data['state'],
                'attempts': min(max(int(data.get('attempts', 0)), 0), 2),
                'diagnosis': str(data.get('diagnosis', ''))[:4000],
                'action': str(data.get('action', ''))[:100],
                'result': str(data.get('result', ''))[:1000],
            }
            model = request.env['odoo.aiops.incident'].sudo()
            item = model.search([('external_key', '=', key)], limit=1)
            if item:
                item.write(values)
            else:
                values['external_key'] = key
                item = model.create(values)
            return Response(json.dumps({'ok': True, 'id': item.id}),
                            status=200, content_type='application/json')
        except (KeyError, TypeError, ValueError, OverflowError):
            return Response(json.dumps({'ok': False, 'error': 'invalid_payload'}),
                            status=400, content_type='application/json')
