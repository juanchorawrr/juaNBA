# Mi NBA

Web personal para registrar partidos vistos, tomar notas, ver resultados y buscar estadísticas. Los datos se actualizan solos cada hora.

## Puesta en marcha (una sola vez, ~5 minutos)
1. Crea una cuenta en github.com y un repositorio **público** nuevo (por ejemplo `mi-nba`).
2. Sube todo el contenido de esta carpeta, **incluida la carpeta oculta `.github`**. Lo más fácil: instala GitHub Desktop, arrastra la carpeta y pulsa Publish. Con la subida por web, la carpeta oculta suele perderse en macOS.
3. En el repo: Settings → Pages → Source: *Deploy from a branch* → rama `main`, carpeta `/ (root)` → Save.
4. En el repo: Actions → "Actualizar datos" → Run workflow. Si pide permisos: Settings → Actions → General → Workflow permissions → *Read and write*.
5. En 1–2 minutos tu web estará en `https://TU_USUARIO.github.io/mi-nba/`.

## Notas
- Tus partidos vistos y notas se guardan en el navegador (pestaña "Mis partidos"). Usa Exportar para hacer copia o pasarlos a otro dispositivo.
- Los datos salen de cdn.nba.com y stats.nba.com (servicios no oficiales). Si stats.nba.com bloquea a GitHub, la web te lo indica arriba y mantiene los últimos datos; los marcadores y el calendario suelen seguir funcionando.
- Para uso personal. No abuses de la frecuencia de descarga.
