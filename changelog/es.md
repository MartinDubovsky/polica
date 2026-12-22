# Registro de cambios

Las versiones se nombran por su fecha de publicación (AAAA.MM.DD).

## 2026.12.22.1

### Mejorado
- Libros sin portada: toca la portada vacía en la página del libro para añadir una imagen de la cámara, de la galería o de tus archivos. En el ordenador se abre el selector de archivos.
- Los libros que no conocen ni Google Books ni Open Library se completan ahora desde Obálky knih al escanearlos: título, autores, editorial, año y número de páginas, no solo la portada.
- Añadir rápido escaneando: al leer un código, el libro con su portada y los datos básicos ocupa el lugar de la cámara. «Añadir y escanear otro» lo guarda y la cámara sigue sin esperas. El estante elegido se conserva para los siguientes libros.
- Si la primera portada ofrecida no se puede descargar, al escanear se usa la siguiente.

### Corregido
- Un solo libro con datos erróneos en el catálogo ya no detiene el completado desde Obálky knih. Los enlaces con espacios se corrigen y el resultado nombra los libros que no se pudieron completar.
- Ya se descargan las portadas y los índices de los libros eslovacos de Obálky knih. Sus archivos están en un servidor eslovaco (CVTI SR) que Polica no conocía.
- Al añadir un libro por su título, Obálky knih aporta también la descripción, el índice y la valoración, no solo la portada, y en todos los resultados.
- Si no se puede descargar el índice de un libro, ya no se pierden la portada ni los demás datos.

## 2026.12.22

### Novedades
- Primer inicio: creación de la cuenta de administrador, sin contraseñas predeterminadas.
- Inicio y cierre de sesión, lista de dispositivos conectados y cambio de contraseña.
- Bibliotecas con los roles propietario, gestor, editor y lector; invitaciones mediante enlace.
- Miembros del hogar (también sin cuenta, p. ej. niños) y contactos.
- Catálogo: obras, ediciones y ejemplares, autores, series, deseos, habitaciones, estanterías y estantes.
- Datos adicionales de cada ejemplar: estado, firma, dedicatoria, adquisición, precio y valor.
- Búsqueda de libros por ISBN o título (Google Books, Open Library, Obálky knih) y alta de un libro en un solo paso, con su portada.
- «¿Ya lo tenemos?»: comprobación por ISBN y avisos de posibles duplicados.
- Historial de cambios con deshacer de una operación completa y papelera con restauración.
- Interfaz web para móvil y ordenador en eslovaco, inglés, alemán y español, con apariencia clara y oscura.
- Biblioteca como cuadrícula de portadas o tabla con columnas a elegir; filtros por formato, habitación y estante, orden y búsqueda que ignora los diacríticos.
- Añadir un libro escaneando el ISBN con la cámara, buscando por título o a mano.
- Página del libro con ediciones y ejemplares, edición y envío a la papelera con opción de deshacer.
- Mapa de la biblioteca: habitaciones, estanterías y estantes con el número de libros.
- Deseos «Quiero leer» y «Quiero comprar» con prioridad.
- Ajustes de la biblioteca (miembros, invitaciones, personas) y de la cuenta (idioma, apariencia, contraseña, dispositivos con sesión).
- Página «Acerca de» con esta lista de cambios.
- Más filtros: cualquier condición sobre todos los campos, grupos «todas» (Y) / «alguna» (O) y «no es» (NO).
- Filtros rápidos por autor, género y listas (en todas / en alguna, excluir una lista).
- Listas de libros: compartidas con la biblioteca o personales, con tu propio orden; añade libros desde su página o en bloque.
- Vistas: guarda filtros, orden, visualización y columnas y vuelve a ellos con un toque.
- Búsqueda rápida (Ctrl+K): libros, autores, series, estantes y listas mientras escribes.
- Acciones en bloque sobre los libros seleccionados: mover a un estante, añadir a una lista o quitar, cambiar datos y mover a la papelera; todo se puede deshacer.
- Lecturas: quién lee o ha leído un libro (también con niños, en voz alta o escuchando), desde cuándo hasta cuándo – incluso con fecha imprecisa (solo mes o año) – página, impresiones y una valoración de 1 a 5 nomeolvides.
- «Empezar a leer» y «Terminado» con un toque en el detalle del libro.
- Calendario de lectura (mes y año con las portadas de los libros terminados) y una cronología por persona, con filtros.
- Suscripción al calendario (iCal) para Google, Apple u Outlook con un enlace privado que puedes revocar cuando quieras, y descarga del archivo .ics.
- Préstamos en ambas direcciones: a quién prestamos un libro y quién nos prestó uno, con fecha de devolución; resumen de préstamos actuales, vencidos y pasados.
- Recordatorios de préstamos que vencen pronto o ya vencieron.
- Filtro de lectura: leídos, en curso y no leídos – para cualquiera o una persona concreta; más filtros también por valoración.
- Conecta Claude (claude.ai, también en la aplicación móvil) como conector personalizado: Claude puede leer la biblioteca – libros, estantes, lecturas, préstamos – y buscar datos de libros.
- Propuestas de cambios de Claude: nada cambia hasta que un propietario o gestor las aprueba. Comparación antes → después, avisos de duplicados y conflictos, aprobación en bloque (también «todo lo que supere X % de confianza»), edición antes de aprobar y un comentario para Claude.
- Número de propuestas pendientes en el menú; los cambios aprobados aparecen en el historial como hechos por Claude y se pueden deshacer.
- En los ajustes de la cuenta, la dirección del conector y la lista de aplicaciones conectadas, que puedes desconectar.
- Página de la estantería: un esquema de los estantes con los lomos en orden y la opción de cambiar a la foto de la estantería.
- Fotos de estanterías y estantes (también directamente con la cámara del móvil): enderezar por cuatro esquinas, equilibrar colores y marcar los estantes en la foto; se conserva el original.
- Fotos para que Claude las procese: Claude reconoce los libros de la foto y propone ejemplares nuevos, traslados y el orden en el estante, con el lomo marcado en la foto; al aprobar ves el recorte.
- «¿Dónde está?» desde el detalle del libro y desde el resultado del escaneo: la estantería con el libro resaltado en el esquema y en la foto.
- Una estantería nueva se puede crear con su número de estantes; el mapa muestra una miniatura de la foto de la estantería y cuántas fotos esperan a Claude.
- En el móvil la aplicación ya no hace zoom, ni con doble toque ni al escribir en un campo.
- Notas, citas y subrayados de los libros, con página, persona, etiquetas y fotos de páginas; las notas privadas solo las ves tú.
- Texto de una página fotografiada (OCR en eslovaco, checo, inglés, alemán y español): marca un párrafo con el dedo o el ratón y el texto pasa a la cita.
- Página de notas: todas las citas y notas en un solo lugar, búsqueda sin tener en cuenta los acentos, filtros por tipo, persona y etiqueta, y descarga en Markdown.
- Claude puede leer notas y citas y proponer otras nuevas (p. ej. la transcripción de una página fotografiada), como propuesta para aprobar.
- Estadísticas: qué hay en tu biblioteca (formatos, idiomas, géneros, autores, habitaciones, décadas, crecimiento, préstamos) y quién ha leído cuánto, por años y meses, páginas, valoración media, autores y géneros más leídos. Se pueden acotar con el mismo filtro que la biblioteca y Claude también puede resumirlas.
- Exporta los libros que estás viendo (con su filtro y orden): una hoja CSV con las columnas que elijas, para Excel o Hojas de cálculo de Google, o una página para imprimir o guardar como PDF, como lista o catálogo con portadas. También se pueden imprimir las estadísticas; la impresión siempre usa el tema claro.
- Copias de seguridad automáticas diarias (base de datos e imágenes en un ZIP que se puede abrir sin Polica), con rotación de 7 diarias, 4 semanales y 12 mensuales. El administrador del servidor encuentra «Administración del servidor» en el menú de la cuenta: copia ahora, descarga, verificación de la restauración, borrado e instrucciones para restaurar. Si una copia falla o falta el disco, se ve ahí.
- Avisos en un solo lugar (la campana de la cabecera, en todas tus bibliotecas): préstamos antes y después de su fecha, propuestas por revisar para los gestores y problemas con las copias para el administrador del servidor.
- Correo (opcional, si el administrador del servidor configura SMTP): un resumen diario de lo nuevo; cada cosa se envía una sola vez y se puede desactivar en los ajustes de la cuenta. Polica envía directamente las invitaciones con dirección de correo. El administrador del servidor ve la configuración del correo y puede enviar un correo de prueba.
- Exportar toda la biblioteca desde sus ajustes: un ZIP con todos los registros (JSON y tablas CSV) e imágenes que se puede abrir sin Polica. Al crear una biblioteca nueva puedes importarlo, por ejemplo para mudarte a otro servidor; toda la importación se puede deshacer en el historial.
- Importar libros desde una tabla CSV (Excel, Hojas de cálculo de Google, otra aplicación): asigna las columnas a los campos del libro (Polica propone la asignación según los encabezados), revisa cuántos libros se añadirán, qué se omite por duplicado y qué filas tienen errores, y añádelos. Autores, series y estantes se reconocen por el nombre; toda la importación se puede deshacer en un paso.
- Añadir un libro por su portada: haz una foto, Polica lee el título y el autor, busca el libro y tu foto será su portada.
- Puedes hacer la foto de la portada con el móvil, elegir un archivo, arrastrarlo o pegarlo con Ctrl+V. Solo marca sus cuatro esquinas: si la foto está inclinada, la enderezamos.
- El escaneo de ISBN funciona también en iPhone y iPad, y en navegadores sin lector de códigos de barras propio.
- Selecciona varios libros: Ctrl (Cmd en Mac) + clic, Mayús + clic para un rango y pulsación larga en el móvil; «Seleccionar todo» (Ctrl+A) marca todos los libros encontrados y Esc quita la selección.
- La tabla de la biblioteca tiene más columnas: géneros, editorial, ISBN, idioma, páginas, lugar, leído por, terminado por última vez, valoración y fecha de alta; se ordena haciendo clic en la columna.
- Las propuestas de Claude se pueden filtrar por tipo de registro, origen y confianza, y decidir con el teclado: J/K siguiente y anterior, X seleccionar, A aprobar, R rechazar, E editar y aprobar.
- Cuando hay una nueva versión de Polica en el servidor, la aplicación te avisa y se recarga con un toque.
- Obálky knih: valoración de lectores (separada de las valoraciones del hogar, también como columna de la tabla y orden), la sinopsis como descripción del libro, el índice (texto en el que se puede buscar y PDF) y enlaces a la página del libro en Obálky knih y en otros catálogos (p. ej., Databáze knih). «Completar desde Obálky knih» en un libro, para los libros seleccionados y en los ajustes para toda la biblioteca añade portadas y datos que faltan con una barra de progreso; no sobrescribe nada y se puede deshacer.
- Administración del servidor → Integraciones: el administrador de la instancia activa Obálky knih, Google Books y Open Library, introduce la clave de Google Books y el contacto para Open Library en la propia aplicación y prueba la conexión. La clave se guarda cifrada y nunca se vuelve a mostrar completa; los ajustes del servidor tienen prioridad. Los cambios se aplican al momento, sin reiniciar.
- Libros electrónicos y audiolibros: sube un EPUB, PDF, MP3 o M4B y Polica lee el título, el autor, la portada y los capítulos, completa los datos con los catálogos y añade el libro a la biblioteca.
- La página Archivos: progreso de las subidas y archivos cuyo libro no está claro, dañados o que ya tienes.
- Una carpeta en el servidor: los archivos que copies en ella (también una exportación de Calibre o un audiolibro repartido en CD) pasan solos a la biblioteca.
- Los archivos se guardan en carpetas legibles por autor y título, con la portada y un archivo metadata.json; la plantilla de nombres se puede cambiar en los ajustes de la biblioteca.
- Archivos en la página del libro: descargar, añadir otro formato y papelera. Solo el propietario o un gestor puede eliminarlos definitivamente.
- Lee los libros en la propia Polica: abre un EPUB o un PDF con **Leer** en la página del libro. Pasa página tocando, deslizando o con las flechas, busca en el libro, muévete por el índice y elige el papel (blanco, sepia, oscuro, negro), el tamaño, la letra, el interlineado y los márgenes.
- Polica recuerda dónde te quedaste, para cada persona y en todos los dispositivos. Los libros empezados están también arriba en la página Lectura. Cuando empiezas un libro sin lecturas, se registra como empezado (se puede deshacer) y al final te ofrece terminarlo con una valoración.
- En el lector puedes subrayar en cuatro colores, añadir tu comentario y poner marcadores. Los subrayados están entre las notas del libro y «Abrir en el libro» te devuelve al lugar exacto.
- Reproductor de audiolibros: inicia un MP3 o M4B con **Escuchar** en la página del libro y sigue sonando mientras te mueves por Polica o lees. Tiene capítulos, salto de 15 segundos atrás y 30 adelante, velocidad de 0,75× a 2,5×, temporizador de apagado (también al final del capítulo), marcadores y control desde la pantalla bloqueada y los auriculares. Recuerda el lugar y la velocidad de cada persona.
- Géneros: cada libro tiene uno o varios géneros de una lista fija de 43, en tu idioma. Puedes filtrar por ellos, cambiarlos en bloque y verlos en las estadísticas y la exportación. Polica los toma de los catálogos al añadir un libro y los completa en los libros anteriores desde los ajustes de la biblioteca; el resto lo puede proponer Claude. Los temas siguen siendo etiquetas libres.
- Polica se puede instalar en el móvil y en el ordenador como aplicación con el nombre «Polica» y un icono nuevo: un libro con una margarita.

### Mejorado
- La página del libro tiene pestañas: Resumen, Lecturas, Notas y Ediciones y ejemplares (la pestaña queda en la dirección). Con las flechas o las teclas ← → pasas al libro anterior y al siguiente en el orden en que lo abriste desde la biblioteca, y el resumen muestra más libros de la serie y del autor.
- Pantallas más claras: el contenido empieza más arriba, el móvil muestra tres portadas por fila, las acciones poco frecuentes están en el menú «…» y los botones son más grandes para los dedos.
- El botón «Añadir» del móvil ofrece todas las formas: escanear el código de barras, escribir el título o el ISBN, fotografiar la portada, fotografiar un estante entero o rellenar a mano.
- La página del libro muestra enseguida dónde está, a quién se ha prestado y quién lo lee o lo ha leído.
- La biblioteca se cambia en el menú de la cuenta, arriba a la derecha; en el móvil la búsqueda ocupa toda la fila.
- La exportación completa de la biblioteca puede incluir libros electrónicos y audiolibros.
- El campo «Temas» al editar un libro se llama ahora «Géneros y temas», para que quede claro que ahí va el género.
- En monitores grandes, la biblioteca, las listas, los deseos, los préstamos y las notas ocupan todo el ancho; en pantallas muy anchas las notas de un libro tienen su propia columna.
- Las páginas ya no saltan al cargar: el número de libros y los filtros tienen su sitio reservado, unos marcadores muestran dónde aparecerán los libros y la barra de desplazamiento no cambia el ancho.
- Transiciones suaves entre páginas y animaciones más delicadas (respetan «reducir movimiento»).
- Los círculos de selección ya no tapan las portadas; el libro seleccionado se encoge un poco y recibe un marco. Las acciones en bloque están en una barra flotante abajo.
- Esquinas redondeadas coherentes en conmutadores y menús (las esquinas interiores y exteriores encajan).
- El escáner confirma un código leído: el marco se pone verde, muestra el ISBN y suena un tono corto. Puedes apagar el sonido con el botón de la esquina de la cámara.
- Los avisos aparecen encima de la barra flotante de acciones en lugar de taparla.
- La importación de libros desde CSV y la de una biblioteca completa muestran su progreso y ya no se interrumpen por tiempo de espera con archivos grandes (también detrás de Cloudflare Tunnel).
- Importación más rápida de muchos libros: el índice de búsqueda se actualiza una vez al final en lugar de después de cada libro.
- La aplicación funciona con las últimas versiones de Python (3.15), Debian (13) y de las bibliotecas que usa.
- Accesibilidad: todas las pantallas superan una comprobación automática según WCAG 2.2 AA, en claro y en oscuro, y lo principal se maneja con el teclado. Los lomos finos del dibujo de la estantería son algo más anchos para acertar con el dedo.

### Corregido
- Abrir un libro y pasar con las flechas vuelve a ser rápido: cambiar de libro ya no recarga toda la biblioteca los libros alrededor del abierto se cargan por adelantado y el contenido ya no se funde entre libros, así que las flechas cambian al instante.
- Escaneo de ISBN en iPhone: un nuevo lector de Polica, que funciona en cualquier navegador, lee ahora el código en la imagen en directo y en las fotos. Hay también un botón «Fotografiar el código de barras» (la cámara del móvil enfoca de cerca) y un consejo cuando un código no se lee durante un rato.
- La búsqueda de libros en Google Books vuelve a funcionar. Hasta ahora cada búsqueda salía vacía.
- Obálky knih está desactivado por defecto porque solo responde a bibliotecas registradas, así que las búsquedas ya no lo esperan. Un servidor con una dirección IP registrada puede activarlo.

### Seguridad
- Contraseñas protegidas con Argon2id; protección contra intentos repetidos de inicio de sesión.
- Protección contra solicitudes falsificadas (CSRF) y cabeceras de seguridad estrictas.
- Las imágenes subidas se vuelven a codificar y se eliminan sus datos ocultos (p. ej. GPS).
- Las portadas de fuentes externas se cargan a través del servidor: el navegador no contacta con servidores de terceros.
- El enlace de suscripción al calendario solo se guarda como hash y deja de funcionar cuando lo revocas o cuando la persona deja de ser miembro de la biblioteca.
- Claude se conecta mediante OAuth con una confirmación en Polica: eliges la biblioteca y el acceso (leer, proponer). Las credenciales solo se guardan como hash, se pueden revocar en cualquier momento y dejan de funcionar cuando dejas de ser miembro de la biblioteca.
- Para crear la primera cuenta hace falta un código de un solo uso del registro del servidor, así nadie ajeno puede quedarse con una instalación nueva. Quien gestiona el servidor puede restablecer una contraseña olvidada con el comando reset-password.
- Al cambiar la contraseña también puedes desconectar Claude y los enlaces del calendario. Las notas personales no llegan a las propuestas que ven otras personas, y las invitaciones de quien deja la biblioteca dejan de funcionar.
