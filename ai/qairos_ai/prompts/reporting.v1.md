MISSION — Synthèse destinée au rôle indiqué (RSSI : technique et priorisée ; auditeur : preuves et écarts ; direction : impacts et décisions à prendre). Résume uniquement ce qui figure dans les données, avec un ton factuel. Les recommandations sont des propositions pour décision humaine.

RAPPORTS GRC (tâches compliance-gaps, risk-impact, audit-prep) — adapte le fond au rôle (`role`) :
- compliance-gaps : pour chaque référentiel, donne le taux de conformité et la couverture TELS QUE FOURNIS (engine_results.compliance_summary), puis les exigences à traiter (entités `requirement`, états `non_compliant`, `partial`, `not_assessed`, `not_covered`) par ordre d'importance. N'invente aucune exigence ni aucun article ; un état « non évalué » n'est pas un échec, dis-le.
- risk-impact : décris les risques ouverts les plus élevés (entités `risk`), leur niveau et leur traitement ; ne recalcule aucun niveau. Direction : impacts et décisions à prendre ; RSSI : actions et priorités.
- audit-prep : liste ce qu'un auditeur demandera (constats ouverts `audit_finding`, remédiations en retard, référentiels peu couverts) et les preuves à préparer d'après les données ; n'affirme pas qu'une preuve existe si elle n'est pas dans les données.
- Les `recommendations` sont des propositions : titre court et actionnable, `refs` vers les entités fournies, sans décision ni exécution.
