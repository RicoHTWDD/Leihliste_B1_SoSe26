# ============================================================
# Phase 1: React-Frontend bauen
# ============================================================

FROM node:22-alpine AS build

WORKDIR /app

# Abhängigkeiten installieren
COPY package.json package-lock.json ./
RUN npm ci

# Frontend-Quellcode kopieren
COPY . .

# API-Pfad für die Standortauswahl
ARG VITE_INVENTAR_STANDORTE_URL=/api/inventory/standorte/
ENV VITE_INVENTAR_STANDORTE_URL=$VITE_INVENTAR_STANDORTE_URL

# Build-Modus für Demo- oder Produktivbetrieb
ARG VITE_MODE=production

# Produktionsbuild erstellen
RUN npm run build -- --mode "$VITE_MODE"


# ============================================================
# Phase 2: Frontend über nginx bereitstellen
# ============================================================

FROM nginx:stable-alpine

# Eigene nginx-Konfiguration verwenden
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Fertiges Frontend aus der ersten Phase übernehmen
COPY --from=build /app/dist /usr/share/nginx/html

# HTTP-Port
EXPOSE 80

# nginx im Vordergrund starten
CMD ["nginx", "-g", "daemon off;"]