"""Interface translations. English texts are the keys; Spanish is the default."""

import re

LANGUAGES = ("es", "en")
_language = "es"


def set_language(language):
    global _language
    _language = language if language in LANGUAGES else "es"


def tr(text, *values):
    """Translate an interface text and insert its values."""
    if _language == "es":
        text = SPANISH.get(text, text)
    return text.format(*values) if values else text


def tr_error(error):
    """Translate the known messages inside an error."""
    text = str(error)
    if _language == "es":
        for pattern, translation in SPANISH_ERRORS:
            text = re.sub(pattern, translation, text)
    return text


SPANISH = {
    # Menus and buttons
    "File": "Archivo",
    "Open...": "Abrir...",
    "Open recent": "Abrir reciente",
    "(None)": "(Ninguno)",
    "Export video (AVI)...": "Exportar vídeo (AVI)...",
    "Import version 1.0 folders...": "Importar carpetas de la versión 1.0...",
    "Show my files": "Mostrar mis archivos",
    "Exit": "Salir",
    "View": "Ver",
    "Fit image to window": "Ajustar la imagen a la ventana",
    "Camera panel": "Panel de la cámara",
    "Language": "Idioma",
    "Camera": "Cámara",
    "Start camera": "Iniciar cámara",
    "Stop camera": "Parar cámara",
    "Record": "Grabar",
    "Stop recording": "Parar grabación",
    "Restore default settings": "Restaurar ajustes",
    "Install camera driver...": "Instalar el driver de la cámara...",
    "Help": "Ayuda",
    "Keyboard shortcuts": "Atajos de teclado",
    "About F200 Studio": "Acerca de F200 Studio",
    "Fit": "Ajustar",
    "Take shot": "Hacer foto",
    "\u25cf Record": "\u25cf Grabar",
    "\u25a0 Stop recording": "\u25a0 Parar grabación",
    # Image types
    "Color": "Color",
    "Infrared": "Infrarrojo",
    "Depth": "Profundidad",
    # Depth and 3D views
    "Points": "Puntos",
    "No color": "Sin color",
    "Only light and shadow, to see the shape.":
        "Solo luces y sombras, para ver la forma.",
    "Colors of the color camera. Needs a file recorded with version 2.0, which "
    "includes the position of that camera.":
        "Colores de la cámara en color. Necesita un archivo grabado con la versión "
        "2.0, que incluye la posición de esa cámara.",
    "Brightness seen by the infrared camera.": "Brillo que ve la cámara infrarroja.",
    "By distance": "Por distancia",
    "The same colors as the depth image.":
        "Los mismos colores que la imagen de profundidad.",
    "Each position in space has its own color: X from green to red, Y from blue to "
    "yellow, and Z from dark to light. Needs the camera calibration.":
        "Cada posición del espacio tiene su color: X de verde a rojo, Y de azul a "
        "amarillo y Z de oscuro a claro. Necesita la calibración de la cámara.",
    "Front": "Frente",
    "Side": "Lado",
    "Top": "Arriba",
    "Distances": "Distancias",
    "Automatic": "Automática",
    "The colors cover all the distances of each image, from the nearest to the "
    "farthest.":
        "Los colores abarcan todas las distancias de cada imagen, de la más cercana "
        "a la más lejana.",
    "Window": "Ventana",
    "All the colors are used around one distance, to see small differences. Click "
    "an object to look at its distance.":
        "Todos los colores se usan alrededor de una distancia, para ver diferencias "
        "pequeñas. Haz clic en un objeto para mirar a su distancia.",
    "Fixed scale": "Escala fija",
    "The same distance always has the same color, from 200 to 1200 mm. Use it to "
    "compare images.":
        "Cada distancia tiene siempre el mismo color, de 200 a 1200 mm. Sirve para "
        "comparar imágenes.",
    "Contour lines": "Curvas de nivel",
    "Lines that join the points at the same distance, like on a map.":
        "Líneas que unen los puntos a la misma distancia, como en un mapa.",
    "Position": "Posición",
    "Distance of the main line, in magenta. Move it to see which points are at that "
    "distance.":
        "Distancia de la curva principal, en magenta. Muévela para ver qué puntos "
        "están a esa distancia.",
    "Drag up or down to change it, or click and type the exact value. With Shift it "
    "changes faster.":
        "Arrastra arriba o abajo para cambiarlo, o haz clic y escribe el valor "
        "exacto. Con Mayús cambia más deprisa.",
    "Contours": "Curvas",
    "Tilt": "Inclinación",
    "Angle of the lines up or down. With 0° they join points at the same distance "
    "from the camera. If it looks down at a table, tilt them until none crosses the "
    "empty table: then they show heights over it.":
        "Ángulo de las curvas hacia arriba o abajo. Con 0° unen puntos a la misma "
        "distancia de la cámara. Si la cámara mira una mesa desde arriba, "
        "inclínalas hasta que ninguna cruce la mesa vacía: así muestran alturas "
        "sobre ella.",
    "Rotation": "Giro",
    "Angle of the lines to the left or right, for example to follow a wall that is "
    "not in front of the camera.":
        "Ángulo de las curvas hacia la izquierda o la derecha, por ejemplo para "
        "seguir una pared que no está de frente a la cámara.",
    "Separation": "Separación",
    "Millimeters between one line and the next. With very few, the lines can be "
    "camera noise.":
        "Milímetros entre una curva y la siguiente. Con muy pocos, las curvas pueden "
        "ser ruido de la cámara.",
    "Hide the rest": "Ocultar lo demás",
    "Remove what is outside the window or the fixed scale. Otherwise, it is darker.":
        "Quitar lo que queda fuera de la ventana o de la escala fija. Si no, se ve "
        "más oscuro.",
    "Distance": "Distancia",
    "Distance at the middle of the window, measured forward from the camera. You "
    "can also click an object in the image.":
        "Distancia en el centro de la ventana, medida hacia delante desde la cámara. "
        "También puedes hacer clic en un objeto de la imagen.",
    "Millimeters that the colors cover. Less depth shows more detail.":
        "Milímetros que abarcan los colores. Con menos profundidad se ve más detalle.",
    # Real distances
    "Measure": "Medir",
    "Nearest": "Más cercano",
    "Farthest": "Más lejano",
    "Distance at the pointer": "Distancia en el ratón",
    "Show the nearest point": "Mostrar el punto más cercano",
    "Show the farthest point": "Mostrar el punto más lejano",
    "Show the distance at the pointer": "Mostrar la distancia bajo el ratón",
    "No depth here": "Sin datos aquí",
    "Real distance from the camera, in millimeters. It is updated with every image.":
        "Distancia real desde la cámara, en milímetros. Se actualiza con cada imagen.",
    "This file does not include the data needed to measure in this image. Try "
    "Infrared or Depth.":
        "Este archivo no incluye los datos necesarios para medir en esta imagen. "
        "Prueba en Infrarrojo o Profundidad.",
    # Button explanations
    "Key {}": "Tecla {}",
    "Show everything again (F). Use the wheel to zoom and drag with the right "
    "button to move. In 3D, drag with the left button to turn.":
        "Volver a verlo todo (F). Usa la rueda para ampliar y arrastra con el botón "
        "derecho para moverte. En 3D, arrastra con el botón izquierdo para girar.",
    "Record the camera to a file (R)": "Grabar la cámara en un archivo (R)",
    "Keep the image shown now and save it (S)":
        "Hacer una foto de lo que se ve ahora y guardarla (S)",
    "Previous frame (left arrow)": "Fotograma anterior (flecha izquierda)",
    "Play or pause (space bar)": "Reproducir o pausar (barra espaciadora)",
    "Next frame (right arrow)": "Fotograma siguiente (flecha derecha)",
    # Keyboard help
    "Open a recording or shot": "Abrir una grabación o foto",
    "Start or stop recording": "Empezar o parar de grabar",
    "Take a shot": "Hacer una foto",
    "Space": "Espacio",
    "Play or pause": "Reproducir o pausar",
    "Previous or next frame": "Fotograma anterior o siguiente",
    "Change the image type": "Cambiar el tipo de imagen",
    "Show or hide the camera panel": "Mostrar u ocultar el panel de la cámara",
    "Export the recording as video": "Exportar la grabación como vídeo",
    "Viewer and recorder for the Intel RealSense F200.":
        "Visor y grabador para la Intel RealSense F200.",
    # Camera
    "\u25cf Connected: {}": "\u25cf Conectada: {}",
    "The camera is off.": "La cámara está apagada.",
    "Starting the camera...": "Iniciando la cámara...",
    "Camera started.": "Cámara iniciada.",
    "Camera support unavailable": "No se puede usar la cámara",
    "Could not start the camera": "No se pudo iniciar la cámara",
    "Check that the camera is connected to a USB 3.0 port and that no other "
    "program is using it. If it worked before, unplug it and plug it in again.": "Comprueba que la cámara está conectada a un puerto "
    "USB 3.0 y que ningún otro programa la está usando. Si antes funcionaba, desenchúfala y vuelve a "
    "enchufarla.",
    "Could not stop the camera": "No se pudo parar la cámara",
    "Camera error": "Error de la cámara",
    "{} frames/s": "{} imágenes/s",
    "Camera driver": "Driver de la cámara",
    "The camera driver is already installed. Reinstall it?":
        "El driver de la cámara ya está instalado. ¿Quieres reinstalarlo?",
    "The camera driver is not installed on this computer.":
        "El driver de la cámara no está instalado en este ordenador.",
    "This opens Intel's official installer. If there is no copy in the drivers "
    "folder, it is first downloaded from Microsoft (42 MB). Windows will ask for "
    "administrator permission.\n\nContinue?": "Se abrirá el instalador oficial de "
    "Intel. Si no hay una copia en la carpeta drivers, antes se descarga de "
    "Microsoft (42 MB). Windows pedirá permiso de administrador.\n\n¿Continuar?",
    "Preparing the camera driver...": "Preparando el driver de la cámara...",
    "Downloading the camera driver: {}%": "Descargando el driver de la cámara: {} %",
    "The camera driver was not installed.": "No se instaló el driver de la cámara.",
    "Finish Intel's installer, reconnect the camera, and then select Start camera.":
        "Termina el instalador de Intel, vuelve a conectar la cámara y pulsa "
        "Iniciar cámara.",
    # Files
    "Name:": "Nombre:",
    "Folder:": "Carpeta:",
    "Change...": "Cambiar...",
    "Select where to save it": "Elige dónde guardarlo",
    "Files cannot be saved in that folder. Select another one.":
        "No se puede guardar en esa carpeta. Elige otra.",
    'Enter a name without any of these: < > : " / \\ | ? *':
        'Escribe un nombre sin estos caracteres: < > : " / \\ | ? *',
    "Enter a shorter name (up to 80 characters).":
        "Escribe un nombre más corto (80 caracteres como máximo).",
    "That name is already in use. Enter another one.":
        "Ese nombre ya existe. Escribe otro.",
    "Save": "Guardar",
    "Discard": "Descartar",
    "Save recording": "Guardar grabación",
    "Duration: {}   Frames: {}": "Duración: {}   Imágenes: {}",
    "Discard this recording? It cannot be recovered afterwards.":
        "¿Descartar esta grabación? Después no se podrá recuperar.",
    "Recording discarded.": "Grabación descartada.",
    "RECORDING": "GRABANDO",
    "Recording. You can name the file when you stop.":
        "Grabando. Podrás poner el nombre al parar.",
    "Recording saved": "Grabación guardada",
    "Recording": "Grabacion",
    "Saving the recording...": "Guardando la grabación...",
    "Recording saved: {}": "Grabación guardada: {}",
    "Nothing was recorded.": "No se grabó nada.",
    "The recording file was not created.": "No se creó el archivo de la grabación.",
    "Could not start the recording": "No se pudo empezar a grabar",
    "Could not save the recording": "No se pudo guardar la grabación",
    "Save shot": "Guardar foto",
    "Shot": "Foto",
    "Shot saved: {}": "Foto guardada: {}",
    "Shot saved": "Foto guardada",
    "Shot discarded.": "Foto descartada.",
    "Could not save the shot": "No se pudo guardar la foto",
    "Recordings and shots": "Grabaciones y fotos",
    "Recordings": "Grabaciones",
    "Shots": "Fotos",
    "Opened: {}": "Abierto: {}",
    "Created with {}.": "Creado con {}.",
    "The file has no calibration: the 3D shape is approximate.":
        "El archivo no incluye la calibración: la forma en 3D es aproximada.",
    "Could not open the file": "No se pudo abrir el archivo",
    "Could not open the folder": "No se pudo abrir la carpeta",
    "Playback error": "Error de reproducción",
    "Start the camera or open a recording or shot (Ctrl+O).":
        "Inicia la cámara o abre una grabación o foto (Ctrl+O).",
    "{} is not available for this image.": "{} no está disponible en esta imagen.",
    "Select a 1.0 recording or shot, or a folder that contains them":
        "Elige una grabación o foto de la 1.0, o una carpeta que las contenga",
    "Import": "Importar",
    "Looking for recordings and shots...": "Buscando grabaciones y fotos...",
    "Importing {} of {}...": "Importando {} de {}...",
    "Nothing was imported.": "No se importó nada.",
    "Imported: {}. Already imported: {}. Failed: {}.":
        "Importadas: {}. Ya estaban importadas: {}. Con error: {}.",
    "No 1.0 recordings or shots were found in that folder.":
        "No hay grabaciones ni fotos de la 1.0 en esa carpeta.",
    "Export video: {}": "Exportar vídeo: {}",
    "AVI video": "Vídeo AVI",
    "Select another image to export it as video":
        "Elige otra imagen para exportarla como vídeo",
    "Exporting video: {}%": "Exportando vídeo: {} %",
    "Video exported: {}": "Vídeo exportado: {}",
    "The video was not exported.": "No se exportó el vídeo.",
    "Could not export the video": "No se pudo exportar el vídeo",
    # Settings panel
    "Camera settings": "Ajustes de la cámara",
    "Start the camera to see and change its settings.":
        "Inicia la cámara para ver y cambiar sus ajustes.",
    "Settings used for this file:": "Ajustes con los que se hizo este archivo:",
    "This file does not include camera settings.":
        "Este archivo no incluye los ajustes de la cámara.",
    "From {} to {}. Default: {}.": "De {} a {}. Valor inicial: {}.",
    "Yes": "Sí",
    "No": "No",
    "{} was not changed: {}": "No se pudo cambiar {}: {}",
    "Not restored: {}": "No se pudo restaurar: {}",
    "Default settings restored.": "Ajustes restaurados.",
    "Color image": "Imagen en color",
    "Accuracy": "Precisión",
    "Selects how many light patterns the camera projects for each depth image. "
    "More patterns measure more accurately, but can reduce the depth frame rate.":
        "Elige cuántos patrones de luz proyecta la cámara para cada imagen de "
        "profundidad. Con más patrones mide con más precisión, pero puede dar "
        "menos imágenes por segundo.",
    "Filter": "Filtro",
    "Selects one of the camera's 8 built-in filters for the depth image. Each "
    "number is a different filter, not a strength: try them and compare noise and "
    "detail at your distance.":
        "Elige uno de los 8 filtros de la cámara para la imagen de profundidad. "
        "Cada número es un filtro distinto, no una intensidad: pruébalos y compara "
        "el ruido y el detalle a tu distancia.",
    "Laser power": "Potencia del láser",
    "Power of the infrared projector used to measure depth. 0 turns it off, so "
    "there is no depth. Reduce it if nearby or shiny objects are overexposed; "
    "increase it for distant or dark objects.":
        "Potencia del proyector infrarrojo con el que mide la profundidad. Con 0 "
        "se apaga y no hay profundidad. Bájala si los objetos cercanos o "
        "brillantes salen quemados; súbela para objetos lejanos u oscuros.",
    "Motion / range": "Movimiento / alcance",
    "Balance between movement and distance. Low values capture moving objects "
    "better; high values measure farther away.":
        "Equilibrio entre movimiento y distancia. Los valores bajos captan mejor lo "
        "que se mueve; los altos miden más lejos.",
    "Minimum confidence": "Confianza mínima",
    "How reliable a depth point must be to be kept. High values remove more "
    "doubtful points and leave more holes; low values keep more points, with more "
    "errors.":
        "Lo fiable que debe ser un punto de profundidad para conservarlo. Los "
        "valores altos quitan más puntos dudosos y dejan más huecos; los bajos "
        "conservan más puntos, con más errores.",
    "Automatic exposure": "Exposición automática",
    "The camera adjusts the brightness of the color image to the light. Turn it "
    "off to set the exposure yourself.":
        "La cámara adapta el brillo de la imagen en color a la luz que hay. "
        "Desactívala para ajustar tú la exposición.",
    "Exposure": "Exposición",
    "How long each color image collects light. High values are brighter, but "
    "moving objects look blurred. Turn off automatic exposure to change it.":
        "Tiempo durante el que cada imagen en color recoge luz. Los valores altos "
        "dan más claridad, pero lo que se mueve sale borroso. Desactiva la "
        "exposición automática para cambiarla.",
    "Gain": "Ganancia",
    "Amplifies the color signal to brighten dark scenes. High values add noise.":
        "Amplifica la señal de color para aclarar escenas oscuras. Los valores "
        "altos añaden ruido.",
    "Brightness": "Brillo",
    "Makes the whole color image lighter or darker.":
        "Aclara u oscurece toda la imagen en color.",
    "Contrast": "Contraste",
    "Difference between the light and dark areas of the color image.":
        "Diferencia entre las zonas claras y oscuras de la imagen en color.",
    "Saturation": "Saturación",
    "Intensity of the colors. Low values look closer to black and white.":
        "Intensidad de los colores. Los valores bajos se acercan al blanco y negro.",
    "Sharpness": "Nitidez",
    "Emphasizes edges in the color image. High values can also emphasize noise.":
        "Resalta los bordes de la imagen en color. Los valores altos también pueden "
        "resaltar el ruido.",
    "Gamma": "Gamma",
    "Changes the brightness of the midtones, with less effect on black and white.":
        "Cambia el brillo de los tonos medios, con menos efecto en el blanco y el "
        "negro.",
    "Hue": "Tono",
    "Shifts all the colors of the image. 0 leaves them unchanged.":
        "Desplaza todos los colores de la imagen. Con 0 no cambian.",
    "Automatic white balance": "Balance de blancos automático",
    "The camera corrects the color of the light so that white looks white. Turn "
    "it off to set it yourself.":
        "La cámara corrige el color de la luz para que lo blanco se vea blanco. "
        "Desactívalo para ajustarlo tú.",
    "White balance": "Balance de blancos",
    "Adjusts the color image to the color of the light, from warm to cool. Turn "
    "off automatic white balance to change it.":
        "Adapta la imagen al color de la luz, de cálida a fría. Desactiva el "
        "balance de blancos automático para cambiarlo.",
    "Backlight compensation": "Compensación de contraluz",
    "Brightens the subject when there is a strong light behind it.":
        "Aclara lo que tienes delante cuando hay una luz fuerte detrás.",
}

# Errors also come from the API, which is in English.
SPANISH_ERRORS = (
    (r"(\S.*) is damaged or is not an F200 Studio file\.",
     r"\1 está dañado o no es un archivo de F200 Studio."),
    (r"File not found: (.*)", r"No se encuentra el archivo: \1"),
    (r"(\S+) is missing from (.*)\.$", r"Falta \1 en \2."),
    (r"Could not read image: (.*)", r"No se pudo leer la imagen: \1"),
    (r"Could not read (.*)", r"No se pudo leer \1"),
    (r"This file uses format (.*), which this version of F200 Studio cannot open\. "
     r"A newer version may be required\.",
     r"Este archivo usa el formato \1, que esta versión de F200 Studio no puede "
     r"abrir. Puede que necesites una versión más nueva."),
    (r"Extract this 1\.0 recording to a folder to open it\.",
     r"Extrae esta grabación de la 1.0 en una carpeta para abrirla."),
    (r"This folder does not contain a completed recording\.",
     r"Esta carpeta no contiene una grabación terminada."),
    (r"The recording contains no frames\.", r"La grabación no contiene imágenes."),
    (r"This shot does not contain any images\.",
     r"Esta foto no contiene ninguna imagen."),
    (r"The image does not include color, infrared, and depth\.",
     r"La imagen no incluye color, infrarrojo y profundidad."),
    (r"(\w+) is not available in this recording\.",
     r"\1 no está disponible en esta grabación."),
    (r"Could not create video: (.*)", r"No se pudo crear el vídeo: \1"),
    (r"The recorded frames are kept in:", r"Lo grabado se conserva en:"),
    (r"Use File > Import version 1\.0 folders to create the recording file from them\.",
     r"Usa Archivo > Importar carpetas de la versión 1.0 para crear el archivo."),
    (r"Could not download the driver: (.*)", r"No se pudo descargar el driver: \1"),
    (r"The downloaded file is not the expected driver\.",
     r"El archivo descargado no es el driver esperado."),
    (r"If you have a copy of (.*), place it in this folder and try again:",
     r"Si tienes una copia de \1, ponla en esta carpeta e inténtalo de nuevo:"),
    (r"Could not extract the driver installer\.",
     r"No se pudo extraer el instalador del driver."),
    (r"Could not load the bundled camera library\. It requires 64-bit Python 3\.11; "
     r"start the app with \"Run F200 Studio\.bat\"\.",
     r"No se pudo cargar la librería de la cámara. Necesita Python 3.11 de 64 bits: "
     r"abre el programa con «Run F200 Studio.bat»."),
)
