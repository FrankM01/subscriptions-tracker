# UI/UX: temas claro y True Dark

Rama `feature/ui-ux-improvements`. Primera mejora: tema oscuro por defecto.

## Tema elegido

Se generaron tres variantes mediante Impeccable Live. El usuario eligió la
variante 3 y precisó que el acento debe ser **púrpura/morado**. La versión final
mantiene el fondo negro real y las estructuras existentes:

| Rol oscuro | Color |
| --- | --- |
| Fondo | `#000000` |
| Panel | `#08060d` |
| Superficie secundaria | `#150d20` |
| Acción principal | `#bd67ff` |
| Importes y gráficos | `#c3a1ff` |
| Texto principal | `#f5f2fa` |

El tema claro conserva superficies claras y utiliza acento morado. Los estados
positivos siguen verdes y errores/avisos conservan colores semánticos propios.
No se añadieron halos ni se cambiaron textos, tipografías o distribuciones.

## Comportamiento

- Sin preferencia guardada se usa oscuro, incluso si el sistema usa claro.
- El botón de sol/luna en la barra superior alterna tema. Su nombre accesible
  indica la acción: «Activar modo claro» / «Activar modo oscuro».
- La elección se guarda en `localStorage` bajo `control-budget.theme` y se
  conserva al navegar, recargar y volver a abrir. Se sincroniza entre pestañas.
- La inicialización en `index.html` aplica el tema antes de React y del flujo
  de autenticación, evitando un destello claro durante el arranque.
- Si el almacenamiento está bloqueado, el cambio sigue funcionando durante
  la visita; no se promete persistencia cuando el navegador no permite guardarla.
- `color-scheme`, `theme-color`, controles de fecha, selecciones y foco siguen
  la paleta activa. En pantallas estrechas la fecha del encabezado se oculta
  para mantener accesibles selector y cierre de sesión.
- El tema corresponde a Control Budget; la pantalla externa de Keycloak
  conserva su propio diseño.

## Implementación y verificación

Los colores de los módulos se centralizan en tokens semánticos de
`frontend/src/styles.css`. `theme.ts` coordina DOM, preferencia y eventos;
`ThemeToggle.tsx` expone el control. No hay cambios de backend ni migraciones.

- 70 pruebas frontend aprobadas, incluidas seis de inicialización, preferencias,
  teclado, almacenamiento bloqueado y sincronización entre pestañas.
- TypeScript, build Vite y dos E2E existentes aprobados.
- Navegador sobre Vite y PostgreSQL temporal: negro real comprobado como
  `rgb(0, 0, 0)`, oscuro con sistema claro, cambio con Enter, recarga persistente,
  formularios, errores, gráfico y tabla. Sin overflow horizontal a 390 y 320 px.
- Pares de color verificados con cálculo WCAG: texto normal mínimo 4.53:1 en
  claro y 7.92:1 en oscuro; texto de botón principal 7.22:1 y 5.81:1; borde de
  control contra superficie 3.21:1 y 3.79:1, respectivamente.
- Nueve capturas finales revisadas en `output/playwright/theme-violet-*.png`.
  Revisión independiente: **SHIP**, sin hallazgos materiales.
- Detector ejecutado una vez: dos avisos sobre Inter, tipografía preexistente
  que se conserva por estar fuera del alcance de la paleta.

La sesión de variantes quedó completada y la barra de Impeccable fue retirada.
La configuración local de Live permite reutilizar el flujo; sus sesiones y
artefactos temporales están excluidos de Git y del contexto Docker.

La imagen local quedó actualizada en el puerto 8000 sin modificar datos personales.
Contenedor saludable y HTTP 200 verificados; el HTML inicia en oscuro y el CSS
publicado contiene el acento morado elegido.
No se crea commit ni se publica la rama automáticamente.
