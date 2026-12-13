{
    'name': 'OdooOps AI - Incidents AIOps',
    'version': '20.0.1.0.0',
    'summary': 'Historique des incidents et diagnostics du moteur AIOps local',
    'category': 'Administration',
    'author': 'Projet personnel OdooOps AI',
    'license': 'LGPL-3',
    'depends': ['base'],
    'data': [
        'security/security.xml',
        'security/ir.access.csv',
        'views/incident_views.xml',
    ],
    'application': True,
    'installable': True,
}