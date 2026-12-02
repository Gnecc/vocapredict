# Borrador de artículo sobre VocaPredict

La idea es escribir sobre el desarrollo de VocaPredict y probarlo con estudiantes de bachillerato. Podemos contar cómo pasamos del cuestionario Hereford a las 48 actividades de RIASEC, cómo se sugieren familias de carreras y cómo la red semántica explica qué intereses respaldan algunas conexiones.

En la prueba histórica, la familia de la carrera declarada apareció entre las cuatro sugerencias en 6,766 de 8,083 perfiles (83.7%). Falta ver qué tan pertinentes y comprensibles les resultan esas sugerencias a estudiantes de bachillerato.

## Ideas para la prueba

Primero necesitamos comprobar que el cuestionario y los resultados funcionen desde un teléfono. La versión de `main` incluye la red semántica y se puede probar tanto en el servidor web como con el piloto Wi-Fi local.

Después podemos contactar a centros de bachillerato y acordar cómo realizar la prueba. Antes de ver las sugerencias, cada estudiante podría decir qué carreras o áreas ya considera, con la opción de indicar que todavía no lo sabe. Al terminar, podemos preguntar qué opciones le interesaron y si entendió la explicación de la red semántica, en caso de que esté disponible en la versión probada.

Con esas pruebas podremos escribir qué funcionó, qué causó confusión y qué conviene mejorar. Todavía queda por definir con qué centros se hará el piloto, cuántos estudiantes participarán y cómo se recogerán sus comentarios.

## Piloto Wi-Fi en macOS

Antes de desconectar la Mac de internet, instala las dependencias desde la raíz del proyecto.

```bash
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
HOMEBREW_NO_INSTALL_CLEANUP=1 brew install dnsmasq
```

En **Ajustes del Sistema → General → Compartir → Compartir Internet**, selecciona
`AdHoc` como origen y Wi-Fi como salida. Configura el nombre y la contraseña
de la red. Si falta `AdHoc`, consulta [cómo crear el servicio local](https://gist.github.com/lr-24/46ab0dc738c5927e034e2059f9110ac4).
Al activar el punto de acceso, la Mac puede desconectarse de tu Wi-Fi habitual.
Confirma el nombre del puente con `ifconfig` y arranca el portal. El ejemplo
usa `bridge100` y la opción de compatibilidad para Node 17 o posterior.

```bash
NODE_OPTIONS=--openssl-legacy-provider sh scripts/piloto-local.sh --portal bridge100
```

Conecta el teléfono al Wi-Fi del piloto. Si aparece un aviso de acceso a la red,
tócalo. También puedes abrir la URL que imprime el lanzador. Completa las
48 actividades, introduce un correo ficticio para la prueba técnica y elige
una familia de interés o «Aún no lo sé». La aplicación guarda un identificador
derivado del correo, las respuestas y las sugerencias en la Mac.

Para terminar, pulsa `Ctrl+C` en la terminal del portal, desactiva **Compartir
Internet** y vuelve a conectarte a tu Wi-Fi habitual.

La persona que coordina el piloto puede exportar las respuestas desde la Mac.
La base y el CSV se guardan en `backend/artifacts/piloto/`. Define
`VOCAPREDICT_PILOT_DIR` al iniciar y al exportar si quieres separar las pruebas
técnicas de las respuestas de campo.

```bash
backend/.venv/bin/python -m backend.pilot
```
