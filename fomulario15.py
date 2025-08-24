import streamlit as st
import json
import os
from datetime import datetime, timedelta
import pandas as pd
import psycopg2  # Importar el conector de PostgreSQL
from psycopg2.extras import RealDictCursor # Para obtener resultados como diccionarios

# --- Configuración de la base de datos PostgreSQL ---
# ADVERTENCIA: NO USAR CREDENCIALES EN CÓDIGO EN PRODUCCIÓN. USAR VARIABLES DE ENTORNO.
DB_CONFIG = {
    "host": "localhost",     # O la IP/nombre de host de tu servidor PostgreSQL
    "user": "postgres",      # Usuario de PostgreSQL
    "password": "Root",      # Tu contraseña de PostgreSQL
    "database": "servicios", # Nombre de tu base de datos
    "port": "5432"           # Puerto por defecto de PostgreSQL
}

def get_db_connection():
    """Establece y devuelve una conexión a la base de datos PostgreSQL."""
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        return conn
    except psycopg2.Error as err:
        st.error(f"Error al conectar a la base de datos PostgreSQL: {err}")
        return None

def create_table_if_not_exists():
    """Crea la tabla de órdenes de servicio si no existe, incluyendo los tipos ENUM."""
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        try:
            # Crear tipo ENUM para prioridad si no existe
            cursor.execute("""
                DO $$ BEGIN
                    CREATE TYPE prioridad_enum AS ENUM ('baja', 'media', 'alta', 'urgente');
                EXCEPTION
                    WHEN duplicate_object THEN null;
                END $$;
            """)
            
            # Crear tipo ENUM para estado si no existe
            cursor.execute("""
                DO $$ BEGIN
                    CREATE TYPE estado_enum AS ENUM ('Pendiente', 'En Proceso', 'Finalizado', 'Cancelado');
                EXCEPTION
                    WHEN duplicate_object THEN null;
                END $$;
            """)
            
            # Crear la tabla ordenes_servicio si no existe
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS ordenes_servicio (
                    id SERIAL PRIMARY KEY,
                    csid VARCHAR(255) NOT NULL,
                    cliente VARCHAR(255) NOT NULL,
                    descripcion TEXT NOT NULL,
                    tecnico VARCHAR(255) NOT NULL,
                    prioridad prioridad_enum NOT NULL,
                    estado estado_enum NOT NULL,
                    fecha_creacion TIMESTAMP NOT NULL,
                    fecha_inicio TIMESTAMP,
                    fecha_finalizacion TIMESTAMP
                )
            """)
            conn.commit()
            # st.success("Tabla 'ordenes_servicio' verificada/creada exitosamente.")
        except psycopg2.Error as err:
            st.error(f"Error al crear la tabla: {err}")
            conn.rollback() # Revertir la transacción en caso de error
        finally:
            cursor.close()
            conn.close()

def cargar_datos_postgres():
    """
    Carga las órdenes de servicio desde la base de datos PostgreSQL.
    """
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor(cursor_factory=RealDictCursor) # Devuelve resultados como diccionarios
        try:
            cursor.execute("SELECT * FROM ordenes_servicio ORDER BY fecha_creacion DESC")
            data = cursor.fetchall()
            # psycopg2.RealDictCursor ya devuelve los resultados de fecha como objetos datetime de Python
            return [dict(row) for row in data] # Convertir RealDictRow a diccionarios normales
        except psycopg2.Error as err:
            st.error(f"Error al cargar datos desde PostgreSQL: {err}")
            return []
        finally:
            cursor.close()
            conn.close()
    return []

def guardar_nueva_orden_postgres(orden):
    """Guarda una nueva orden en la base de datos PostgreSQL."""
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        try:
            sql = """
                INSERT INTO ordenes_servicio (csid, cliente, descripcion, tecnico, prioridad, estado, fecha_creacion, fecha_inicio, fecha_finalizacion)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id  -- PostgreSQL utiliza RETURNING para obtener el ID generado
            """
            val = (
                orden['csid'], orden['cliente'], orden['descripcion'], orden['tecnico'],
                orden['prioridad'], orden['estado'], orden['fecha_creacion'],
                orden['fecha_inicio'], orden['fecha_finalizacion']
            )
            cursor.execute(sql, val)
            new_id = cursor.fetchone()[0] # Obtener el ID generado por RETURNING
            conn.commit()
            return new_id
        except psycopg2.Error as err:
            st.error(f"Error al guardar nueva orden en PostgreSQL: {err}")
            conn.rollback()
            return None
        finally:
            cursor.close()
            conn.close()
    return None

def actualizar_orden_postgres(orden_id, updates):
    """Actualiza campos de una orden en la base de datos PostgreSQL."""
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        try:
            set_clauses = []
            values = []
            for key, value in updates.items():
                set_clauses.append(f"{key} = %s")
                values.append(value)
            
            sql = f"UPDATE ordenes_servicio SET {', '.join(set_clauses)} WHERE id = %s"
            values.append(orden_id)
            
            cursor.execute(sql, tuple(values))
            conn.commit()
            return cursor.rowcount > 0 # Retorna True si se actualizó al menos 1 fila
        except psycopg2.Error as err:
            st.error(f"Error al actualizar orden en PostgreSQL: {err}")
            conn.rollback()
            return False
        finally:
            cursor.close()
            conn.close()
    return False

def actualizar_ordenes_por_csid_postgres(csid, updates):
    """Actualiza todas las órdenes de un CSID específico en la base de datos PostgreSQL."""
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        try:
            set_clauses = []
            values = []
            for key, value in updates.items():
                set_clauses.append(f"{key} = %s")
                values.append(value)
            
            sql = f"UPDATE ordenes_servicio SET {', '.join(set_clauses)} WHERE csid = %s"
            values.append(csid)
            
            cursor.execute(sql, tuple(values))
            conn.commit()
            return cursor.rowcount # Retorna el número de filas actualizadas
        except psycopg2.Error as err:
            st.error(f"Error al actualizar órdenes por CSID en PostgreSQL: {err}")
            conn.rollback()
            return 0
        finally:
            cursor.close()
            conn.close()
    return 0

# --- Funciones auxiliares ---
def format_datetime(dt):
    """Formatea un objeto datetime a string, manejando None."""
    if dt is None:
        return "N/A"
    return dt.strftime("%d/%m/%Y %H:%M")

def calculate_duration(start_dt, end_dt):
    """Calcula la duración entre dos fechas."""
    if start_dt and end_dt:
        duration = end_dt - start_dt
        days = duration.days
        hours, remainder = divmod(duration.seconds, 3600)
        minutes, _ = divmod(remainder, 60)
        
        duration_parts = []
        if days > 0:
            duration_parts.append(f"{days}d")
        if hours > 0:
            duration_parts.append(f"{hours}h")
        if minutes > 0:
            duration_parts.append(f"{minutes}m")
        
        return " ".join(duration_parts) if duration_parts else "0m"
    return "N/A"

# --- Gestión del estado de la aplicación con Streamlit ---
# Solo cargamos los datos y creamos la tabla una vez al iniciar la aplicación
if 'ordenes_initialized' not in st.session_state:
    create_table_if_not_exists()
    st.session_state.ordenes = cargar_datos_postgres() # Usar la nueva función de carga
    st.session_state.ordenes_initialized = True

if 'filtro_csid_activo' not in st.session_state: 
    st.session_state.filtro_csid_activo = ""

# --- Funciones de la aplicación (adaptadas para Streamlit y PostgreSQL) ---
def crear_orden_gui(csid, cliente, descripcion, tecnico, prioridad):
    """Permite al usuario crear una nueva orden de servicio."""
    if not all([csid, cliente, descripcion, tecnico]):
        st.error("Por favor, completa todos los campos.")
        return

    nueva_orden_data = {
        'csid': csid,
        'cliente': cliente,
        'descripcion': descripcion,
        'tecnico': tecnico,
        'prioridad': prioridad,
        'estado': 'Pendiente',
        'fecha_creacion': datetime.now(),
        'fecha_inicio': None,
        'fecha_finalizacion': None
    }
    
    new_id = guardar_nueva_orden_postgres(nueva_orden_data) # Usar la nueva función de guardado
    if new_id:
        st.success("✅ ¡Orden creada exitosamente!")
        # Recargar datos de la DB para reflejar el cambio
        st.session_state.ordenes = cargar_datos_postgres()
        # Limpiar campos después de crear
        for key in ['csid_input', 'cliente_input', 'descripcion_input', 'tecnico_input']:
            if key in st.session_state:
                del st.session_state[key]
        st.rerun()  # Forzar re-ejecución para limpiar inputs y actualizar tabla
    else:
        st.error("❌ Falló la creación de la orden.")

def actualizar_estado_gui(orden_id, new_status):
    """Actualiza el estado de una orden existente."""
    orden_encontrada = next((orden for orden in st.session_state.ordenes if orden['id'] == orden_id), None)

    if orden_encontrada:
        if orden_encontrada['estado'] == new_status:
            st.info(f"La orden ya está en estado '{new_status}'.")
            return
        if orden_encontrada['estado'] in ['Finalizado', 'Cancelado'] and new_status != orden_encontrada['estado']:
            st.warning("No se puede cambiar el estado de una orden ya Finalizada o Cancelada.")
            return

        updates = {'estado': new_status}

        if new_status == 'En Proceso' and orden_encontrada['fecha_inicio'] is None:
            updates['fecha_inicio'] = datetime.now()
        elif new_status == 'Finalizado' and orden_encontrada['fecha_finalizacion'] is None:
            updates['fecha_finalizacion'] = datetime.now()
        elif new_status == 'Cancelado':
            if orden_encontrada['fecha_inicio'] and orden_encontrada['fecha_finalizacion'] is None:
                updates['fecha_finalizacion'] = datetime.now()
        
        if actualizar_orden_postgres(orden_id, updates): # Usar la nueva función de actualización
            st.success(f"✅ Orden {orden_id} actualizada a estado '{new_status}' con éxito.")
            st.session_state.ordenes = cargar_datos_postgres() # Recargar datos
            st.rerun() # Forzar re-ejecución para actualizar la tabla
        else:
            st.error(f"❌ Falló la actualización de la orden {orden_id}.")
    else:
        st.error(f"Orden con ID {orden_id} no encontrada.")

def actualizar_estado_por_csid_gui(csid, new_status):
    """Actualiza el estado de todas las órdenes de un CSID específico."""
    ordenes_csid = [orden for orden in st.session_state.ordenes if orden['csid'] == csid]
    
    if not ordenes_csid:
        st.error(f"No se encontraron órdenes para el CSID '{csid}'.")
        return
    
    # Verificar si hay órdenes ya finalizadas o canceladas
    ordenes_finalizadas = [orden for orden in ordenes_csid if orden['estado'] in ['Finalizado', 'Cancelado']]
    if ordenes_finalizadas and new_status not in ['Finalizado', 'Cancelado']:
        st.warning(f"Algunas órdenes del CSID '{csid}' ya están Finalizadas o Canceladas y no se pueden cambiar.")
    
    # Filtrar órdenes que pueden ser actualizadas
    ordenes_actualizables = [orden for orden in ordenes_csid if orden['estado'] not in ['Finalizado', 'Cancelado'] or orden['estado'] == new_status]
    
    if not ordenes_actualizables:
        st.info(f"No hay órdenes actualizables para el CSID '{csid}'.")
        return
    
    # Verificar si ya están en el estado solicitado
    ordenes_mismo_estado = [orden for orden in ordenes_actualizables if orden['estado'] == new_status]
    if len(ordenes_mismo_estado) == len(ordenes_actualizables):
        st.info(f"Todas las órdenes del CSID '{csid}' ya están en estado '{new_status}'.")
        return
    
    # Preparar las actualizaciones
    updates = {'estado': new_status}
    
    # Manejar fechas según el nuevo estado
    if new_status == 'En Proceso':
        # Solo actualizar fecha_inicio si no existe
        for orden in ordenes_actualizables:
            if orden['fecha_inicio'] is None:
                updates['fecha_inicio'] = datetime.now()
                break
    elif new_status == 'Finalizado':
        updates['fecha_finalizacion'] = datetime.now()
    elif new_status == 'Cancelado':
        # Si alguna orden está en proceso, marcar fecha de finalización
        for orden in ordenes_actualizables:
            if orden['fecha_inicio'] and orden['fecha_finalizacion'] is None:
                updates['fecha_finalizacion'] = datetime.now()
                break
    
    # Actualizar en la base de datos por CSID
    filas_actualizadas = actualizar_ordenes_por_csid_postgres(csid, updates) # Usar la nueva función de actualización por CSID
    
    if filas_actualizadas > 0:
        st.success(f"✅ {filas_actualizadas} orden(es) del CSID '{csid}' actualizada(s) a estado '{new_status}' con éxito.")
        st.session_state.ordenes = cargar_datos_postgres()  # Recargar datos
        st.rerun()  # Forzar re-ejecución para actualizar la tabla
    else:
        st.error(f"❌ No se pudieron actualizar las órdenes del CSID '{csid}'.")

def aplicar_filtro_csid_gui():
    """Aplica el filtro por CSID y muestra todas las órdenes para ese CSID."""
    csid_seleccionado = st.session_state.csid_filter_input
    if csid_seleccionado == "Todas las Órdenes":
        st.session_state.filtro_csid_activo = ""
        st.info("Mostrando todas las órdenes.")
    else:
        st.session_state.filtro_csid_activo = csid_seleccionado
        st.info(f"Mostrando todas las órdenes para el CSID: '{csid_seleccionado}'.")

def limpiar_filtro_gui():
    """Limpia el filtro y muestra todas las órdenes."""
    st.session_state.filtro_csid_activo = "" 
    st.info("Mostrando todas las órdenes de servicio.")
    st.rerun()  # Forzar re-ejecución para aplicar el cambio

def modificar_orden_gui(orden_id_mod, new_csid, new_cliente, new_descripcion, new_tecnico, new_prioridad):
    """Modifica los detalles de una orden de servicio existente."""
    if not orden_id_mod:
        st.error("Por favor, introduce el ID de la orden a modificar.")
        return

    orden_encontrada = next((orden for orden in st.session_state.ordenes if orden['id'] == orden_id_mod), None)

    if orden_encontrada:
        updates = {}
        if new_csid:
            updates['csid'] = new_csid
        if new_cliente:
            updates['cliente'] = new_cliente
        if new_descripcion:
            updates['descripcion'] = new_descripcion
        if new_tecnico:
            updates['tecnico'] = new_tecnico
        if new_prioridad: 
            updates['prioridad'] = new_prioridad
        
        if updates and actualizar_orden_postgres(orden_id_mod, updates): # Usar la nueva función de actualización
            st.success(f"✅ Orden {orden_id_mod} modificada con éxito.")
            st.session_state.ordenes = cargar_datos_postgres()  # Recargar datos
            # Limpiar campos de modificación después de la actualización exitosa
            for key in ['mod_csid_input', 'mod_cliente_input', 'mod_descripcion_input', 'mod_tecnico_input', 'mod_prioridad_input']:
                if key in st.session_state:
                    del st.session_state[key]
            st.rerun()  # Forzar re-ejecución para actualizar la tabla y limpiar campos
        elif not updates:
            st.warning("No se proporcionaron campos para modificar.")
        else:
            st.error(f"❌ Falló la modificación de la orden {orden_id_mod}.")
    else:
        st.error(f"Orden con ID {orden_id_mod} no encontrada para modificar.")

def generar_pdf_contenido_gui(orden_id):
    """Genera el contenido de "PDF" y lo muestra en un expander."""
    orden_encontrada = next((orden for orden in st.session_state.ordenes if orden['id'] == orden_id), None)

    if orden_encontrada:
        content = f"""
        *****************************************************
        ORDEN DE SERVICIO #{orden_encontrada['id']}
        Generado el: {format_datetime(datetime.now())}
        *****************************************************

        Detalles del Cliente:
          CSID del Cliente: {orden_encontrada['csid']}
          Nombre del Cliente: {orden_encontrada['cliente']}

        Detalles del Servicio:
          Descripción: {orden_encontrada['descripcion']}
          Técnico Asignado: {orden_encontrada['tecnico']}
          Prioridad: {orden_encontrada['prioridad'].capitalize()}
          Estado: {orden_encontrada['estado']}

        Cronología del Servicio:
          Fecha de Creación: {format_datetime(orden_encontrada['fecha_creacion'])}
          Fecha de Inicio: {format_datetime(orden_encontrada['fecha_inicio'])}
          Fecha de Finalización: {format_datetime(orden_encontrada['fecha_finalizacion'])}
          Tiempo Empleado: {calculate_duration(orden_encontrada['fecha_inicio'], orden_encontrada['fecha_finalizacion'])}

        *****************************************************
        Sistema de Gestión de Órdenes de Servicio
        """
        
        with st.expander(f"📄 Contenido PDF - Orden #{orden_encontrada['id']}"):
            st.code(content, language='text')
            st.download_button(
                label="Descargar PDF (texto)",
                data=content,
                file_name=f"orden_servicio_{orden_encontrada['id']}.txt",
                mime="text/plain"
            )
        st.success(f"Contenido de la orden {orden_id} generado. Despliega el 'PDF' para verlo.")
    else:
        st.error(f"Orden con ID {orden_id} no encontrada.")

def generar_pdf_contenido_por_csid_gui(csid):
    """Genera el contenido de "PDF" para todas las órdenes de un CSID específico."""
    ordenes_csid = [orden for orden in st.session_state.ordenes if orden['csid'] == csid]
    
    if not ordenes_csid:
        st.error(f"No se encontraron órdenes para el CSID '{csid}'.")
        return
    
    content = f"""
    *****************************************************
    REPORTE DE ÓRDENES DE SERVICIO - CSID: {csid}
    Generado el: {format_datetime(datetime.now())}
    Total de Órdenes: {len(ordenes_csid)}
    *****************************************************
    
    """
    
    for i, orden in enumerate(ordenes_csid, 1):
        content += f"""
    ORDEN #{orden['id']} ({i}/{len(ordenes_csid)})
    ─────────────────────────────────────────────────────
    Detalles del Cliente:
      CSID del Cliente: {orden['csid']}
      Nombre del Cliente: {orden['cliente']}

    Detalles del Servicio:
      Descripción: {orden['descripcion']}
      Técnico Asignado: {orden['tecnico']}
      Prioridad: {orden['prioridad'].capitalize()}
      Estado: {orden['estado']}

    Cronología del Servicio:
      Fecha de Creación: {format_datetime(orden['fecha_creacion'])}
      Fecha de Inicio: {format_datetime(orden['fecha_inicio'])}
      Fecha de Finalización: {format_datetime(orden['fecha_finalizacion'])}
      Tiempo Empleado: {calculate_duration(orden['fecha_inicio'], orden['fecha_finalizacion'])}
    
    """
    
    content += f"""
    *****************************************************
    Sistema de Gestión de Órdenes de Servicio
    """
    
    with st.expander(f"📄 Reporte PDF - CSID: {csid} ({len(ordenes_csid)} órdenes)"):
        st.code(content, language='text')
        st.download_button(
            label="Descargar Reporte PDF (texto)",
            data=content,
            file_name=f"reporte_ordenes_csid_{csid}.txt",
            mime="text/plain"
        )
    st.success(f"Reporte para el CSID '{csid}' generado. Despliega el 'PDF' para verlo.")


# --- Interfaz de Usuario de Streamlit ---
st.set_page_config(layout="wide", page_title="Gestión de Órdenes de Servicio")

st.title("📋 Gestión de Órdenes de Servicio")

# Crear pestañas en la parte superior
tab1, tab2, tab3 = st.tabs(["➕ Crear Orden", "👁️ Ver y Filtrar Órdenes", "✏️ Modificar Orden"])

with tab1:
    st.header("Crear Nueva Orden de Servicio")
    with st.container(border=True):
        col_csid, col_cliente = st.columns(2)
        with col_csid:
            csid_input = st.text_input("CSID del Cliente:", key="csid_input", value=st.session_state.get("csid_input", ""))
        with col_cliente:
            cliente_input = st.text_input("Nombre del Cliente:", key="cliente_input", value=st.session_state.get("cliente_input", ""))
        
        col_desc, col_tec = st.columns(2)
        with col_desc:
            descripcion_input = st.text_area("Descripción del Servicio:", height=60, key="descripcion_input", value=st.session_state.get("descripcion_input", ""))
        with col_tec:
            tecnico_input = st.text_input("Técnico Asignado:", key="tecnico_input", value=st.session_state.get("tecnico_input", ""))
            prioridad_options = ['baja', 'media', 'alta', 'urgente']
            current_prioridad = st.session_state.get("prioridad_input", "baja")
            prioridad_input = st.selectbox("Prioridad:", prioridad_options, index=prioridad_options.index(current_prioridad), key="prioridad_input")

        st.button("➕ Crear Orden", on_click=lambda: crear_orden_gui(csid_input, cliente_input, descripcion_input, tecnico_input, prioridad_input), type="primary")

with tab2:
    st.header("Órdenes de Servicio Activas")
    with st.container(border=True):
        col_filter, col_clear = st.columns([0.7, 0.3])
        with col_filter:
            # Obtener CSIDs únicos para el selectbox
            unique_csids = sorted(list(set([orden['csid'] for orden in st.session_state.ordenes if orden['csid']])))
            csid_filter_options = ["Todas las Órdenes"] + unique_csids
            
            # Usar st.selectbox para el filtro por CSID
            current_filter = st.session_state.filtro_csid_activo if st.session_state.filtro_csid_activo else "Todas las Órdenes"
            current_index = csid_filter_options.index(current_filter) if current_filter in csid_filter_options else 0
            
            st.selectbox("Filtrar por CSID:", csid_filter_options, 
                         key="csid_filter_input",
                         on_change=aplicar_filtro_csid_gui,
                         index=current_index)

        with col_clear:
            st.button("🔄 Mostrar Todas", on_click=limpiar_filtro_gui, use_container_width=True)

    ordenes_a_mostrar = st.session_state.ordenes

    # Aplicar filtro por CSID si no es "Todas las Órdenes"
    if st.session_state.filtro_csid_activo and st.session_state.filtro_csid_activo != "Todas las Órdenes":
        filter_text = st.session_state.filtro_csid_activo.lower()
        ordenes_a_mostrar = [
            o for o in ordenes_a_mostrar
            if filter_text == o['csid'].lower()  # Filtrar por CSID exacto para esta opción
        ]

    # Preparar datos para pandas DataFrame
    if ordenes_a_mostrar:
        df_data = []
        for orden in sorted(ordenes_a_mostrar, key=lambda x: x['fecha_creacion'], reverse=True):
            es_alerta = False
            if orden['prioridad'] == 'urgente' and orden['estado'] == 'Pendiente':
                horas_desde_creacion = (datetime.now() - orden['fecha_creacion']).total_seconds() / 3600
                if horas_desde_creacion > 1:  # Alerta si lleva más de 1 hora pendiente
                    es_alerta = True
            
            df_data.append({
                "ID": orden['id'],
                "CSID": orden.get('csid', ''),  # Asegurarse de que CSID exista
                "Cliente": orden['cliente'],
                "Descripción": orden['descripcion'],
                "Técnico": orden['tecnico'],
                "Prioridad": orden['prioridad'].capitalize(),
                "Estado": orden['estado'],
                "Creación": format_datetime(orden['fecha_creacion']),
                "Inicio": format_datetime(orden['fecha_inicio']),
                "Finalización": format_datetime(orden['fecha_finalizacion']),
                "Tiempo": calculate_duration(orden['fecha_inicio'], orden['fecha_finalizacion']),
                "Es Alerta": es_alerta  # Columna interna para estilos
            })
        df = pd.DataFrame(df_data)

        # Convertir a HTML para aplicar estilos condicionales a las filas
        def highlight_alert(s):
            return ['background-color: #FEE2E2; color: #991B1B; font-weight: bold'] * len(s) if s['Es Alerta'] else [''] * len(s)

        # Ocultar la columna 'Es Alerta' ya que solo se usa para estilizar
        st.dataframe(df.style.apply(highlight_alert, axis=1), hide_index=True, use_container_width=True,
                     column_order=["ID", "CSID", "Cliente", "Descripción", "Técnico", "Prioridad", "Estado", "Creación", "Inicio", "Finalización", "Tiempo"])

        # --- Acciones sobre órdenes seleccionadas (por CSID y Fecha) ---
        st.subheader("Acciones por Orden Específica (CSID + Fecha)") 
        with st.container(border=True):
            # Selectbox para elegir CSID
            csids_disponibles = sorted(list(set([orden['csid'] for orden in ordenes_a_mostrar if orden['csid']])))
            if csids_disponibles:
                selected_csid_for_action = st.selectbox("Seleccionar CSID:", csids_disponibles, key="selected_csid_action")
                
                # Filtrar órdenes del CSID seleccionado
                ordenes_del_csid = [orden for orden in ordenes_a_mostrar if orden['csid'] == selected_csid_for_action]
                
                # Inicializar variables
                selected_orden_id = None
                selected_orden = None
                
                if len(ordenes_del_csid) > 1:
                    # Si hay múltiples órdenes, mostrar selectbox para elegir por fecha de creación
                    st.info(f"CSID: {selected_csid_for_action} - {len(ordenes_del_csid)} orden(es) encontrada(s). Selecciona una orden específica:")
                    
                    # Crear opciones para el selectbox con fecha de creación y descripción
                    orden_options = []
                    for orden in sorted(ordenes_del_csid, key=lambda x: x['fecha_creacion'], reverse=True):
                        fecha_str = format_datetime(orden['fecha_creacion'])
                        descripcion_corta = orden['descripcion'][:50] + "..." if len(orden['descripcion']) > 50 else orden['descripcion']
                        estado = orden['estado']
                        option_text = f"ID:{orden['id']} - {fecha_str} - {estado} - {descripcion_corta}"
                        orden_options.append((option_text, orden['id']))
                    
                    selected_option = st.selectbox(
                        "Seleccionar Orden Específica:",
                        options=[opt[0] for opt in orden_options],
                        key="selected_orden_especifica"
                    )
                    
                    # Obtener el ID de la orden seleccionada
                    selected_orden_id = next(opt[1] for opt in orden_options if opt[0] == selected_option)
                    selected_orden = next(orden for orden in ordenes_del_csid if orden['id'] == selected_orden_id)
                    
                    # Mostrar detalles de la orden seleccionada
                    st.write(f"**Orden seleccionada:** ID {selected_orden['id']} - Estado: {selected_orden['estado']} - Técnico: {selected_orden['tecnico']}")
                    
                elif len(ordenes_del_csid) == 1:
                    # Solo una orden para este CSID
                    selected_orden = ordenes_del_csid[0]
                    selected_orden_id = selected_orden['id']
                    st.info(f"CSID: {selected_csid_for_action} - 1 orden encontrada")
                    st.write(f"**Orden:** ID {selected_orden['id']} - Estado: {selected_orden['estado']} - Técnico: {selected_orden['tecnico']}")
                
                # Botones de acción para la orden específica seleccionada (solo si hay orden seleccionada)
                if selected_orden_id and selected_orden:
                    col_action1, col_action2, col_action3, col_action4 = st.columns(4)
                    with col_action1:
                        st.button("▶️ Iniciar", 
                                 on_click=lambda orden_id=selected_orden_id: actualizar_estado_gui(orden_id, "En Proceso"), 
                                 use_container_width=True,
                                 disabled=selected_orden['estado'] in ['Finalizado', 'Cancelado', 'En Proceso'])
                    with col_action2:
                        st.button("✅ Finalizar", 
                                 on_click=lambda orden_id=selected_orden_id: actualizar_estado_gui(orden_id, "Finalizado"), 
                                 use_container_width=True,
                                 disabled=selected_orden['estado'] in ['Finalizado', 'Cancelado'])
                    with col_action3:
                        st.button("❌ Cancelar", 
                                 on_click=lambda orden_id=selected_orden_id: actualizar_estado_gui(orden_id, "Cancelado"), 
                                 use_container_width=True,
                                 disabled=selected_orden['estado'] in ['Finalizado', 'Cancelado'])
                    with col_action4:
                        st.button("📄 Ver PDF", 
                                 on_click=lambda csid_param=selected_csid_for_action: generar_pdf_contenido_por_csid_gui(csid_param), 
                                 use_container_width=True)
            else:
                st.warning("No hay CSIDs disponibles para realizar acciones.")
    else:
        st.info("No hay órdenes de servicio creadas aún con este filtro.")

with tab3:
    st.header("Modificar Orden de Servicio")
    with st.container(border=True):
        st.markdown("Introduce el ID de la orden a modificar y los nuevos valores. Deja los campos en blanco si no quieres modificarlos.")
        
        col_mod_id, col_mod_csid = st.columns(2)
        with col_mod_id:
            mod_order_id_input = st.number_input("ID de Orden a Modificar:", min_value=1, value=st.session_state.get("mod_order_id_input", 1), key="mod_order_id_input")
        with col_mod_csid:
            mod_csid_input = st.text_input("Nuevo CSID del Cliente:", key="mod_csid_input", value=st.session_state.get("mod_csid_input", ""))

        col_mod_cliente, col_mod_tecnico = st.columns(2)
        with col_mod_cliente:
            mod_cliente_input = st.text_input("Nuevo Nombre del Cliente:", key="mod_cliente_input", value=st.session_state.get("mod_cliente_input", ""))
        with col_mod_tecnico:
            mod_tecnico_input = st.text_input("Nuevo Técnico Asignado:", key="mod_tecnico_input", value=st.session_state.get("mod_tecnico_input", ""))
        
        mod_descripcion_input = st.text_area("Nueva Descripción del Servicio:", height=60, key="mod_descripcion_input", value=st.session_state.get("mod_descripcion_input", ""))
        
        prioridad_options_mod = [''] + ['baja', 'media', 'alta', 'urgente']  # Opción en blanco para no modificar
        mod_prioridad_input = st.selectbox("Nueva Prioridad:", prioridad_options_mod, key="mod_prioridad_input", index=prioridad_options_mod.index(st.session_state.get("mod_prioridad_input", "")))

        st.button("✏️ Actualizar Orden", on_click=lambda: modificar_orden_gui(
            mod_order_id_input,
            mod_csid_input,
            mod_cliente_input,
            mod_descripcion_input,
            mod_tecnico_input,
            mod_prioridad_input
        ), type="secondary")

