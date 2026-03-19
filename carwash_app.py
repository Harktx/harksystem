import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime
import hashlib

# ==================== CONEXIÓN A LA BASE DE DATOS ====================
conn = sqlite3.connect('carwash.db', check_same_thread=False)
c = conn.cursor()

# Crear tablas si no existen
c.execute('''CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                level INTEGER NOT NULL
             )''')

c.execute('''CREATE TABLE IF NOT EXISTS vehicles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                marca TEXT,
                modelo TEXT,
                placa TEXT,
                num_serie TEXT,
                cliente TEXT,
                fecha_recepcion TEXT,
                area TEXT,
                paso_actual INTEGER DEFAULT 0,
                estado TEXT DEFAULT 'Recibido',
                fecha_entrega TEXT,
                realizado_por TEXT,
                es_urgente INTEGER DEFAULT 0
             )''')

# Agregar columna es_urgente si no existe
try:
    c.execute("ALTER TABLE vehicles ADD COLUMN es_urgente INTEGER DEFAULT 0")
except sqlite3.OperationalError:
    pass

# Usuarios por defecto
c.execute("SELECT COUNT(*) FROM users")
if c.fetchone()[0] == 0:
    usuarios_default = [
        ('trabajador1', hashlib.sha256('1234'.encode()).hexdigest(), 1),
        ('supervisor', hashlib.sha256('1234'.encode()).hexdigest(), 2),
        ('admin', hashlib.sha256('admin123'.encode()).hexdigest(), 3)
    ]
    c.executemany("INSERT INTO users (username, password, level) VALUES (?,?,?)", usuarios_default)
    conn.commit()

# ==================== FUNCIONES AUXILIARES ====================
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def login():
    st.title("🦈 HARK Gestión 🦈")
    st.subheader("Iniciar sesión")
    
    username = st.text_input("Usuario")
    password = st.text_input("Contraseña", type="password")
    
    if st.button("Entrar"):
        hashed = hash_password(password)
        c.execute("SELECT level FROM users WHERE username=? AND password=?", (username, hashed))
        resultado = c.fetchone()
        if resultado:
            st.session_state.logged_in = True
            st.session_state.username = username
            st.session_state.level = resultado[0]
            st.rerun()
        else:
            st.error("Usuario o contraseña incorrectos")

# ==================== PÁGINA PRINCIPAL ====================
if 'logged_in' not in st.session_state:
    login()
else:
    st.sidebar.title(f"👤 {st.session_state.username}")
    st.sidebar.write(f"Nivel: **{st.session_state.level}**")
    
    if st.sidebar.button("Cerrar sesión"):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()

    opciones_menu = ["Ingresar Vehículo"]
    if st.session_state.level >= 2:
        opciones_menu.append("Ver Vehículos Pendientes")
    if st.session_state.level == 3:
        opciones_menu.extend(["Estadísticas y Reportes", "Gestión de Usuarios"])

    menu = st.sidebar.radio("Menú", opciones_menu)

    # ===================== Ingreso de Vehículo (sin validar placa única) =====================
    if menu == "Ingresar Vehículo":
        st.header("🚦 Ingreso de Vehículo")
        
        col1, col2 = st.columns(2)
        with col1:
            marca = st.text_input("Marca")
            modelo = st.text_input("Modelo")
            placa = st.text_input("Placa")
        with col2:
            num_serie = st.text_input("Número de Serie")
            cliente = st.text_input("Cliente")
        
        area = st.selectbox("Área a la que va", ["Lavado General", "Detailing", "Show Room"])
        es_urgente = st.checkbox("🚨 Marcar como URGENTE (brinca al primer lugar de esta cola)")
        
        if st.button("Guardar Vehículo"):
            if not placa.strip():
                st.error("La placa es obligatoria.")
            else:
                fecha = datetime.now().strftime("%Y-%m-%d %H:%M")
                c.execute("""INSERT INTO vehicles 
                             (marca, modelo, placa, num_serie, cliente, fecha_recepcion, area, es_urgente)
                             VALUES (?,?,?,?,?,?,?,?)""",
                          (marca.strip(), modelo.strip(), placa.strip().upper(), 
                           num_serie.strip(), cliente.strip(), fecha, area, 1 if es_urgente else 0))
                conn.commit()
                prioridad = "🚨 URGENTE" if es_urgente else "Normal"
                st.success(f"✅ Vehículo {placa.upper()} guardado en **{area}** ({prioridad})")

    # ===================== Ver Vehículos Pendientes (con colores por tiempo) =====================
    elif menu == "Ver Vehículos Pendientes":
        st.header("🏎️ Colas de Asignación por Área")
        
        c.execute("""SELECT id, placa, cliente, area, paso_actual, estado, fecha_recepcion, es_urgente 
                     FROM vehicles WHERE estado != 'Entregado'""")
        df = pd.DataFrame(c.fetchall(), columns=["ID", "Placa", "Cliente", "Área", "Paso", "Estado", "Recepción", "es_urgente"])
        
        if df.empty:
            st.info("No hay vehículos pendientes.")
        else:
            df['Recepción'] = pd.to_datetime(df['Recepción'])
            ahora = datetime.now()
            df['Tiempo transcurrido'] = (ahora - df['Recepción']).dt.total_seconds() / 3600
            df['Tiempo'] = df['Tiempo transcurrido'].round(1).astype(str) + ' hrs'
            df['Urgente'] = df['es_urgente'].map({1: '🚨 SÍ', 0: 'No'})

            def color_por_tiempo(row):
                tiempo = row['Tiempo transcurrido']
                if tiempo < 3:
                    return ['background-color: #d4edda; color: #155724'] * len(row)  # Verde
                elif 3 <= tiempo < 6:
                    return ['background-color: #fff3cd; color: #856404'] * len(row)  # Naranja
                else:
                    return ['background-color: #f8d7da; color: #721c24'] * len(row)  # Rojo

            areas = ["Lavado General", "Detailing", "Show Room"]
            for area_name in areas:
                with st.expander(f"**{area_name}** — {len(df[df['Área']==area_name])} vehículos", expanded=True):
                    df_area = df[df['Área'] == area_name].copy()
                    if df_area.empty:
                        st.info("Vacía")
                        continue
                    
                    df_area = df_area.sort_values(by=['es_urgente', 'Recepción'], ascending=[False, True])
                    
                    styled = df_area.style.apply(color_por_tiempo, axis=1)
                    styled = styled.hide(axis="columns", subset=["Tiempo transcurrido", "es_urgente"])
                    
                    st.dataframe(
                        styled,
                        use_container_width=True,
                        hide_index=True,
                        column_config={
                            "Placa": st.column_config.TextColumn("Placa", width="medium"),
                            "Cliente": st.column_config.TextColumn("Cliente", width="large"),
                            "Urgente": st.column_config.TextColumn("Prioridad", width="small"),
                            "Tiempo": st.column_config.TextColumn("Tiempo en cola", width="small")
                        }
                    )

            st.subheader("Actualizar estado de cualquier vehículo")
            vehiculo_id = st.number_input("ID del vehículo", min_value=1, step=1)
            accion = st.selectbox("Acción", ["Avanzar un paso", "Marcar como Entregado"])
            
            if st.button("Ejecutar acción"):
                c.execute("SELECT paso_actual FROM vehicles WHERE id=?", (vehiculo_id,))
                row = c.fetchone()
                if not row:
                    st.error("ID no encontrado.")
                else:
                    paso_actual = row[0]
                    if accion == "Avanzar un paso":
                        nuevo_paso = paso_actual + 1
                        if nuevo_paso > 3:
                            st.warning("Ya completó los 3 pasos.")
                        else:
                            c.execute("UPDATE vehicles SET paso_actual=? WHERE id=?", (nuevo_paso, vehiculo_id))
                            conn.commit()
                            st.success(f"Avanzado a paso {nuevo_paso}")
                            st.rerun()
                    else:
                        fecha_ent = datetime.now().strftime("%Y-%m-%d %H:%M")
                        c.execute("""UPDATE vehicles 
                                     SET estado='Entregado', 
                                         fecha_entrega=?, 
                                         realizado_por=? 
                                     WHERE id=?""",
                                  (fecha_ent, st.session_state.username, vehiculo_id))
                        conn.commit()
                        st.success("✅ Entregado")
                        st.rerun()

    # ===================== Estadísticas y Reportes =====================
    elif menu == "Estadísticas y Reportes":
        st.header("📊 Estadísticas y Reportes")
        
        df_total = pd.read_sql_query("SELECT * FROM vehicles", conn)
        
        if df_total.empty:
            st.info("Aún no hay vehículos registrados.")
        else:
            st.subheader("Resumen general")
            st.dataframe(df_total[['placa', 'cliente', 'area', 'estado', 'fecha_recepcion', 'fecha_entrega']])
            
            df_total['fecha_recepcion'] = pd.to_datetime(df_total['fecha_recepcion'])
            df_total['fecha_entrega'] = pd.to_datetime(df_total['fecha_entrega'], errors='coerce')
            df_entregados = df_total[df_total['estado'] == 'Entregado'].copy()
            if not df_entregados.empty:
                df_entregados['tiempo_horas'] = (df_entregados['fecha_entrega'] - df_entregados['fecha_recepcion']).dt.total_seconds() / 3600
                st.subheader("Tiempo promedio de entrega por área (horas)")
                tiempo_promedio = df_entregados.groupby('area')['tiempo_horas'].mean().round(1)
                st.bar_chart(tiempo_promedio)

            df_total['dia'] = df_total['fecha_recepcion'].dt.date
            por_dia = df_total.groupby('dia').size()
            st.subheader("Vehículos ingresados por día")
            st.line_chart(por_dia)

    # ===================== Gestión de Usuarios =====================
    elif menu == "Gestión de Usuarios":
        st.header("👤 Gestión de Usuarios")

        c.execute("SELECT id, username, level FROM users ORDER BY level DESC, username")
        df_usuarios = pd.DataFrame(c.fetchall(), columns=["ID", "Usuario", "Nivel"])
        st.subheader("Usuarios actuales")
        st.dataframe(df_usuarios, hide_index=True)

        st.subheader("Crear nuevo usuario")
        col1, col2, col3 = st.columns(3)
        with col1:
            nuevo_usuario = st.text_input("Nombre de usuario")
        with col2:
            nueva_contrasena = st.text_input("Contraseña", type="password")
        with col3:
            nuevo_nivel = st.selectbox("Nivel", [1, 2, 3])

        if st.button("Crear usuario"):
            if nuevo_usuario and nueva_contrasena:
                hashed = hash_password(nueva_contrasena)
                try:
                    c.execute("INSERT INTO users (username, password, level) VALUES (?,?,?)",
                              (nuevo_usuario, hashed, nuevo_nivel))
                    conn.commit()
                    st.success(f"Usuario **{nuevo_usuario}** creado (nivel {nuevo_nivel})")
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.error("Ese nombre de usuario ya existe.")
            else:
                st.warning("Completa usuario y contraseña.")

        st.subheader("Cambiar contraseña")
        usuario_cambio = st.selectbox("Usuario", df_usuarios["Usuario"].tolist(), key="cambio_pass")
        pass_nueva = st.text_input("Nueva contraseña", type="password", key="pass_nueva")
        if st.button("Actualizar contraseña"):
            if pass_nueva:
                hashed = hash_password(pass_nueva)
                c.execute("UPDATE users SET password=? WHERE username=?", (hashed, usuario_cambio))
                conn.commit()
                st.success(f"Contraseña de **{usuario_cambio}** actualizada.")
            else:
                st.warning("Ingresa una nueva contraseña.")

        st.subheader("Eliminar usuario")
        usuario_elim = st.selectbox("Usuario a eliminar", df_usuarios["Usuario"].tolist(), key="elim")
        if st.button("Eliminar"):
            if usuario_elim == st.session_state.username:
                st.error("No puedes eliminar tu propia cuenta.")
            else:
                c.execute("DELETE FROM users WHERE username=?", (usuario_elim,))
                conn.commit()
                st.success(f"Usuario **{usuario_elim}** eliminado.")
                st.rerun()

    st.sidebar.caption("🦈 HARK 2026 🦈")
