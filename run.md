# Recommended
.\start-uba.ps1

# If MongoDB or Elasticsearch are not already running, open PowerShell as Administrator first.
# Non-admin shells cannot start Windows services.

# Test Elasticsearch:
curl -u elastic:YOUR_PASSWORD http://localhost:9200

# Then set the same password in .env:
ES_HOST=http://localhost:9200
ES_USER=elastic
ES_PASSWORD=YOUR_PASSWORD

# Frontend:
http://localhost:5173

# Backend:
http://localhost:8000/health

# First-run login:
admin / admin12345

# Change ES_PASSWORD in .env to your real local Elasticsearch password.
