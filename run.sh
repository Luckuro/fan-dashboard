#!/bin/bash
# Lanza el dashboard. Con sudo para poder cambiar el perfil térmico.
if [ "$EUID" -ne 0 ]; then
  echo "Ejecutando sin sudo → solo lectura (no se puede cambiar perfil térmico)"
  echo "Para control completo: sudo bash run.sh"
  echo ""
fi
python3 "$(dirname "$0")/fan_dashboard.py"
