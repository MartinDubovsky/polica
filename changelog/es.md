# Registro de cambios

Las versiones se nombran por su fecha de publicación (AAAA.MM.DD).

## Próximamente

### Novedades
- Primer inicio: creación de la cuenta de administrador, sin contraseñas predeterminadas.
- Inicio y cierre de sesión, lista de dispositivos conectados y cambio de contraseña.
- Bibliotecas con los roles propietario, administrador, editor y lector; invitaciones mediante enlace.
- Miembros del hogar (también sin cuenta, p. ej. niños) y contactos.
- Catálogo: obras, ediciones y ejemplares, autores, series, deseos, habitaciones, estanterías y baldas.
- Datos adicionales de cada ejemplar: estado, firma, dedicatoria, adquisición, precio y valor.
- Búsqueda de libros por ISBN o título (Google Books, Open Library, Obálky knih) y alta de un libro en un solo paso, con su portada.
- «¿Ya lo tenemos?»: comprobación por ISBN y avisos de posibles duplicados.
- Historial de cambios con deshacer de una operación completa y papelera con restauración.

### Seguridad
- Contraseñas protegidas con Argon2id; protección contra intentos repetidos de inicio de sesión.
- Protección contra solicitudes falsificadas (CSRF) y cabeceras de seguridad estrictas.
- Las imágenes subidas se vuelven a codificar y se eliminan sus datos ocultos (p. ej. GPS).
