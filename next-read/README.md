# Next Read · Oráculo Lector

Recomendador de lectura conectado a tu base de datos de Notion y potenciado por Gemini, construido con funciones serverless en Python para **Vercel** y una interfaz *glassmorphism* inspirada en **Book Wrapped**.

## Variables de entorno (local y Vercel)

- `NOTION_TOKEN`: Token de tu integración de Notion.
- `NOTION_DATABASE_ID`: ID o URL de tu base de datos de Libros en Notion.
- `GEMINI_API_KEY`: Clave de API de Google AI Studio / Gemini (para *Misma Atmósfera* y *Mood libre*).

## Arranque local

Ejecuta `Abrir_Next_Read.bat` o:

```bash
python server.py
```

Se abrirá en `http://127.0.0.1:8766`.

## Despliegue en Vercel

1. Sube esta carpeta a un repositorio o despliégala con `vercel`.
2. Configura `NOTION_TOKEN`, `NOTION_DATABASE_ID` y `GEMINI_API_KEY` en *Settings → Environment Variables*.
