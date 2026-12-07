# Service IA (qairos-ai)

Le prototype IA de la camarade n'est **pas encore livré** ; ce dossier contient pour l'instant :

- `mock/` : service simulé et déterministe conforme à `contracts/ai-service.md`
  (`AI_MOCK_MODE=ok|hallucinate|bad_algo|weak|late|cycle|garbage|error`), utilisé par les tests du Core ;
- aucun accès à la base du Core : le Core envoie un *context bundle* et valide la réponse.

Lancer le mock : `AI_MOCK_MODE=ok uvicorn ai.mock.app:app --port 8001`, puis dans `.env` :
`AI_ENABLED=true`, `AI_URL=http://localhost:8001`, `AI_SERVICE_TOKEN=<jeton>`.
