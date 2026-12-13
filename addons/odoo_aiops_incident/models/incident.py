from odoo import fields, models


class AIOpsIncident(models.Model):
    _name = 'odoo.aiops.incident'
    _description = 'Incident technique OdooOps AI'
    _order = 'create_date desc, id desc'
    _rec_name = 'reference'

    reference = fields.Char(required=True, readonly=True, index=True)
    external_key = fields.Char(required=True, readonly=True, index=True, copy=False)
    started_at = fields.Datetime(string='Detection UTC', readonly=True)
    alertname = fields.Char(string='Type', readonly=True)
    instance = fields.Char(string='Instance', readonly=True)
    severity = fields.Selection([
        ('low', 'Faible'), ('medium', 'Moyenne'), ('high', 'Elevee'),
        ('critical', 'Critique')], default='high', readonly=True)
    state = fields.Selection([
        ('new', 'Nouveau'), ('diagnosing', 'Diagnostic'),
        ('remediating', 'Remediation'), ('resolved', 'Resolu'),
        ('manual', 'Intervention requise')], default='new', required=True)
    attempts = fields.Integer(string='Tentatives', readonly=True)
    diagnosis = fields.Text(string='Diagnostic (JSON)', readonly=True)
    action = fields.Char(string='Playbook', readonly=True)
    result = fields.Text(string='Resultat', readonly=True)

    def action_close(self):
        self.write({'state': 'resolved'})
