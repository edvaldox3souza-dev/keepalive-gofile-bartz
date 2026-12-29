# keepalive-gofile-bartz

Servico Docker (Python + Node) para o Render free, sem plano pago.

- GET /health: JSON com last_success, self_pings, last_self_ping, last_error e contadores.
- Self-ping na URL publica (RENDER_EXTERNAL_URL) a cada 10 minutos.
- Gofile RxSFAJll: na inicializacao e a cada 9 dias, baixa 10 MiB e cancela o restante do download.
- Em falha do Gofile, retry em 1 hora; last_success so e gravado apos o download parcial.

Deploy: Web Service Docker no Render, plano free (ver render.yaml).
