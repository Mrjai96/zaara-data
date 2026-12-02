import streamlit as st
from database import init_db, query, execute, scalar, log_action, database_stats, create_backup, restore_backup
from auth import login_screen, require_login, logout_button, hash_password
from ui import sidebar, page_header, metric
from datetime import date, datetime
import pandas as pd

st.set_page_config(page_title="Zaara World | Company Management", page_icon="🌐", layout="wide")
# Streamlit Community Cloud stores configured secrets in st.secrets, not necessarily
# in process environment variables. Read the initial-admin settings before DB setup.
for _secret_name in ("ZAARA_ADMIN_EMAIL", "ZAARA_ADMIN_PASSWORD"):
    if _secret_name in st.secrets and not __import__("os").environ.get(_secret_name):
        __import__("os").environ[_secret_name] = str(st.secrets[_secret_name])
init_db()
if not st.session_state.get("user"):
    login_screen()
    st.stop()
user=st.session_state["user"]
sidebar(user)
logout_button()
page=st.session_state.get("page","Dashboard")
page_header(page, f"Welcome, {user['full_name']}")

def df_table(sql, params=()):
    rows=query(sql, params)
    return pd.DataFrame([dict(r) for r in rows])

def add_form(title, fields, table, columns=None):
    with st.expander(f"➕ Add {title}", expanded=False):
        with st.form(f"add_{table}"):
            vals={}
            for key,label,kind in fields:
                if kind=="date": vals[key]=st.date_input(label, value=date.today()).isoformat()
                elif kind=="number": vals[key]=st.number_input(label, min_value=0.0, step=100.0)
                elif kind=="long": vals[key]=st.text_area(label)
                else: vals[key]=st.text_input(label)
            ok=st.form_submit_button(f"Save {title}", type="primary")
        if ok:
            cols=columns or [x[0] for x in fields]
            execute(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join(['?']*len(cols))})", tuple(vals[c] for c in cols))
            log_action(user["id"], f"Created {title}")
            st.success(f"{title} added.")
            st.rerun()

def show_table(title, sql, params=()):
    st.subheader(title)
    data=df_table(sql,params)
    if data.empty: st.info("No records yet. Use the Add section to create your first record.")
    else: st.dataframe(data, use_container_width=True, hide_index=True)


def delete_section(title, table, label_sql, *, exclude_ids=()):
    """Show a confirmation-protected delete action for one selected database row."""
    st.subheader(f"Delete {title}")
    rows = query(label_sql)
    excluded = {int(x) for x in exclude_ids}
    rows = [r for r in rows if int(r["id"]) not in excluded]
    if not rows:
        st.caption(f"No {title.lower()} available to delete.")
        return
    options = {}
    for r in rows:
        values = [str(r[k]) for k in r.keys() if k != "id" and r[k] not in (None, "")]
        label = f"#{r['id']} — {' | '.join(values[:2]) or 'Record'}"
        options[label] = int(r["id"])
    singular = title[:-1] if title.endswith("s") else title
    with st.form(f"delete_{table}"):
        selected_label = st.selectbox(f"Select {singular} to delete", list(options))
        confirm = st.checkbox(f"I understand this will permanently delete the selected {singular.lower()}.")
        submitted = st.form_submit_button(f"Delete selected {singular}", type="secondary")
    if submitted:
        if not confirm:
            st.error("Please confirm the deletion before continuing.")
        else:
            record_id = options[selected_label]
            execute(f"DELETE FROM {table} WHERE id=?", (record_id,))
            log_action(user["id"], f"Deleted {title} record #{record_id}")
            st.success(f"{singular} deleted.")
            st.rerun()

if page=="Dashboard":
    c1,c2,c3,c4=st.columns(4)
    metric(c1,"Employees",scalar("SELECT COUNT(*) FROM employees"))
    metric(c2,"Departments",scalar("SELECT COUNT(*) FROM departments"))
    metric(c3,"Active Projects",scalar("SELECT COUNT(*) FROM projects WHERE status='In Progress'"))
    metric(c4,"Open Tasks",scalar("SELECT COUNT(*) FROM tasks WHERE status!='Completed'"))
    c5,c6,c7=st.columns(3)
    metric(c5,"Pending Leave Requests",scalar("SELECT COUNT(*) FROM leaves WHERE status='Pending'"))
    metric(c6,"Clients",scalar("SELECT COUNT(*) FROM clients"))
    metric(c7,"Unpaid Invoices",scalar("SELECT COUNT(*) FROM invoices WHERE status!='Paid'"))
    left,right=st.columns(2)
    with left:
        st.subheader("Recent tasks")
        show_table(" ", "SELECT title, assigned_to, due_date, status, priority FROM tasks ORDER BY id DESC LIMIT 8")
    with right:
        st.subheader("Recent activity")
        show_table(" ", "SELECT action, created_at FROM activity_logs ORDER BY id DESC LIMIT 8")
    st.caption("Dashboard figures update from the records entered in each module.")

elif page=="Employees":
    add_form("Employee",[("employee_code","Employee ID","text"),("full_name","Full name","text"),("email","Email","text"),("phone","Phone","text"),("department","Department","text"),("designation","Designation","text"),("joining_date","Joining date","date"),("employment_status","Status","text")],"employees")
    show_table("Employee directory","SELECT * FROM employees ORDER BY id DESC")
    delete_section("Employees", "employees", "SELECT id, employee_code, full_name FROM employees ORDER BY id DESC")
elif page=="Departments":
    add_form("Department",[("name","Department name","text"),("manager","Department manager","text"),("description","Description","long")],"departments")
    show_table("Departments","SELECT * FROM departments ORDER BY name")
    delete_section("Departments", "departments", "SELECT id, name, manager FROM departments ORDER BY id DESC")
elif page=="Attendance":
    add_form("Attendance record",[("employee_name","Employee name / ID","text"),("attendance_date","Date","date"),("check_in","Check-in time (e.g. 09:00)","text"),("check_out","Check-out time (e.g. 18:00)","text"),("status","Status (Present / Absent / Half Day / Late)","text"),("notes","Notes","long")],"attendance")
    show_table("Attendance records","SELECT * FROM attendance ORDER BY attendance_date DESC")
    delete_section("Attendance records", "attendance", "SELECT id, employee_name, attendance_date, status FROM attendance ORDER BY id DESC")
elif page=="Leave Management":
    add_form("Leave request",[("employee_name","Employee name / ID","text"),("leave_type","Leave type","text"),("start_date","Start date","date"),("end_date","End date","date"),("reason","Reason","long")],"leaves")
    st.subheader("Review requests")
    data=df_table("SELECT * FROM leaves ORDER BY id DESC")
    if not data.empty:
        st.dataframe(data,use_container_width=True,hide_index=True)
        pending=query("SELECT id, employee_name, leave_type FROM leaves WHERE status='Pending'")
        if pending:
            opts={f"#{r['id']} — {r['employee_name']} ({r['leave_type']})":r['id'] for r in pending}
            with st.form("leave_review"):
                choice=st.selectbox("Request",list(opts))
                decision=st.selectbox("Decision",["Approved","Rejected"])
                if st.form_submit_button("Update decision"):
                    execute("UPDATE leaves SET status=? WHERE id=?",(decision,opts[choice]))
                    log_action(user["id"],f"{decision} leave request #{opts[choice]}")
                    st.rerun()
    else: st.info("No leave requests yet.")
    delete_section("Leave requests", "leaves", "SELECT id, employee_name, leave_type, start_date FROM leaves ORDER BY id DESC")
elif page=="Projects":
    add_form("Project",[("name","Project name","text"),("client","Client","text"),("manager","Project manager","text"),("start_date","Start date","date"),("due_date","Due date","date"),("status","Status (Not Started / In Progress / On Hold / Completed)","text"),("progress","Progress description","long")],"projects")
    show_table("Projects","SELECT * FROM projects ORDER BY id DESC")
    delete_section("Projects", "projects", "SELECT id, name, client, status FROM projects ORDER BY id DESC")
elif page=="Tasks":
    add_form("Task",[("title","Task title","text"),("project","Project","text"),("assigned_to","Assigned to","text"),("due_date","Due date","date"),("priority","Priority (Low / Medium / High)","text"),("status","Status (To Do / In Progress / Completed)","text"),("description","Description","long")],"tasks")
    show_table("Tasks","SELECT * FROM tasks ORDER BY id DESC")
    delete_section("Tasks", "tasks", "SELECT id, title, assigned_to, status FROM tasks ORDER BY id DESC")
elif page=="Clients":
    add_form("Client",[("company_name","Company / client name","text"),("contact_person","Contact person","text"),("email","Email","text"),("phone","Phone","text"),("address","Address","long")],"clients")
    show_table("Clients","SELECT * FROM clients ORDER BY id DESC")
    delete_section("Clients", "clients", "SELECT id, company_name, contact_person FROM clients ORDER BY id DESC")
elif page=="Payroll":
    add_form("Payroll record",[("employee_name","Employee name / ID","text"),("pay_month","Pay month (e.g. Nov 2026)","text"),("basic_salary","Basic salary","number"),("allowances","Allowances","number"),("deductions","Deductions","number"),("payment_status","Payment status","text")],"payroll")
    data=df_table("SELECT *, (basic_salary + allowances - deductions) AS net_salary FROM payroll ORDER BY id DESC")
    st.subheader("Payroll register")
    if data.empty: st.info("No payroll records yet.")
    else: st.dataframe(data,use_container_width=True,hide_index=True)
    delete_section("Payroll records", "payroll", "SELECT id, employee_name, pay_month, payment_status FROM payroll ORDER BY id DESC")
    st.caption("Configure statutory deductions and verify payroll calculations with your accountant before production use.")
elif page=="Finance":
    add_form("Invoice",[("invoice_number","Invoice number","text"),("client","Client","text"),("issue_date","Issue date","date"),("due_date","Due date","date"),("amount","Amount (₹)","number"),("status","Status (Unpaid / Paid / Overdue)","text")],"invoices")
    add_form("Expense",[("category","Expense category","text"),("description","Description","long"),("expense_date","Expense date","date"),("amount","Amount (₹)","number"),("paid_to","Paid to","text")],"expenses")
    show_table("Invoices","SELECT * FROM invoices ORDER BY id DESC")
    show_table("Expenses","SELECT * FROM expenses ORDER BY id DESC")
    delete_section("Invoices", "invoices", "SELECT id, invoice_number, client, status FROM invoices ORDER BY id DESC")
    delete_section("Expenses", "expenses", "SELECT id, category, description, amount FROM expenses ORDER BY id DESC")
elif page=="Meetings":
    add_form("Meeting",[("title","Meeting title","text"),("meeting_date","Meeting date","date"),("meeting_time","Meeting time","text"),("participants","Participants","text"),("location","Location / meeting link","text"),("agenda","Agenda","long")],"meetings")
    show_table("Meetings","SELECT * FROM meetings ORDER BY meeting_date DESC")
    delete_section("Meetings", "meetings", "SELECT id, title, meeting_date, meeting_time FROM meetings ORDER BY id DESC")
elif page=="Reports":
    st.subheader("Company reports")
    tabs=st.tabs(["Headcount","Attendance","Projects","Finance"])
    with tabs[0]: show_table("Employees by department","SELECT department, COUNT(*) AS employee_count FROM employees GROUP BY department")
    with tabs[1]: show_table("Attendance by status","SELECT status, COUNT(*) AS records FROM attendance GROUP BY status")
    with tabs[2]: show_table("Projects by status","SELECT status, COUNT(*) AS projects FROM projects GROUP BY status")
    with tabs[3]:
        income=scalar("SELECT COALESCE(SUM(amount),0) FROM invoices WHERE status='Paid'")
        expenses=scalar("SELECT COALESCE(SUM(amount),0) FROM expenses")
        a,b,c=st.columns(3); metric(a,"Paid invoices",f"₹{income:,.2f}"); metric(b,"Recorded expenses",f"₹{expenses:,.2f}"); metric(c,"Difference",f"₹{income-expenses:,.2f}")
        show_table("Invoice register","SELECT * FROM invoices")
elif page=="Notifications":
    show_table("Recent activity / notifications","SELECT action, created_at FROM activity_logs ORDER BY id DESC")
elif page=="User Management":
    if user["role"] not in ("Super Admin","Admin"):
        st.error("Only an administrator can manage user accounts.")
    else:
        with st.expander("Create user account"):
            with st.form("new_user"):
                name=st.text_input("Full name"); email=st.text_input("Email"); password=st.text_input("Temporary password",type="password")
                role=st.selectbox("Role",["Admin","HR Manager","Manager","Team Leader","Employee","Accountant"])
                if st.form_submit_button("Create account"):
                    if name and email and len(password)>=8:
                        execute("INSERT INTO users(full_name,email,password_hash,role) VALUES(?,?,?,?)",(name,email.lower(),hash_password(password),role))
                        st.success("User created.")
                    else: st.error("Enter name, email and a password of at least 8 characters.")
        show_table("User accounts","SELECT id,full_name,email,role,created_at FROM users")
        other_super_admins = scalar("SELECT COUNT(*) FROM users WHERE role='Super Admin' AND id != ?", (user["id"],))
        protected_ids = [user["id"]]
        if other_super_admins == 0:
            protected_ids.extend([r["id"] for r in query("SELECT id FROM users WHERE role='Super Admin'")])
        delete_section("User accounts", "users", "SELECT id, full_name, email, role FROM users ORDER BY id DESC", exclude_ids=protected_ids)
elif page=="Settings":
    st.subheader("Company settings")
    st.write("Company name: **Zaara World**")
    st.subheader("SQLite database status")
    stats = database_stats()
    size_mb = stats["size_bytes"] / (1024 * 1024)
    c1, c2, c3 = st.columns(3)
    c1.metric("Database tables", stats["table_count"])
    c2.metric("User accounts", stats["user_count"])
    c3.metric("Database size", f"{size_mb:.2f} MB")
    st.caption(f"Active database file: {stats['path']}")
    st.info("SQLite stores data in one database file. On Streamlit Community Cloud, the app's local filesystem is not guaranteed to persist across rebuilds or instance replacement. Download backups regularly and keep a copy outside the server.")
    if user["role"] in ("Super Admin", "Admin"):
        st.subheader("Database backup")
        st.write("Download a consistent backup of all Zaara World tables. Store it somewhere safe, not in a public GitHub repository.")
        try:
            backup_bytes = create_backup()
            from datetime import datetime as _dt
            backup_name = f"zaara_world_backup_{_dt.now().strftime('%Y%m%d_%H%M%S')}.db"
            st.download_button("⬇️ Download SQLite backup", data=backup_bytes, file_name=backup_name,
                               mime="application/x-sqlite3", use_container_width=True)
        except Exception as exc:
            st.error(f"Could not create database backup: {exc}")
        st.subheader("Restore database backup")
        st.warning("Restoring replaces the current database with the uploaded backup. Download a backup of the current database first.")
        uploaded_backup = st.file_uploader("Choose a Zaara World .db backup", type=["db", "sqlite", "sqlite3"], key="restore_db_file")
        with st.form("restore_database_form"):
            confirm_restore = st.checkbox("I understand that restoring will replace the current database.")
            restore_submit = st.form_submit_button("Restore uploaded database", type="primary")
        if restore_submit:
            if not uploaded_backup:
                st.error("Choose a database backup file first.")
            elif not confirm_restore:
                st.error("Confirm that you want to replace the current database.")
            else:
                try:
                    restore_backup(uploaded_backup.getvalue())
                    st.success("Database restored successfully. Please sign in again using an account from the restored backup.")
                    st.session_state.pop("user", None)
                    st.rerun()
                except Exception as exc:
                    st.error(f"Restore failed. The current database was not intentionally replaced: {exc}")
    else:
        st.caption("Database backup and restore are available to administrators only.")
    st.subheader("Change your password")
    with st.form("change_password"):
        old=st.text_input("Current password",type="password"); new=st.text_input("New password (minimum 8 characters)",type="password")
        if st.form_submit_button("Update password"):
            from auth import verify_password
            row=query("SELECT password_hash FROM users WHERE id=?",(user["id"],))
            if row and verify_password(old,row[0]["password_hash"]) and len(new)>=8:
                execute("UPDATE users SET password_hash=? WHERE id=?",(hash_password(new),user["id"]))
                st.success("Password updated. Please log in again.")
            else: st.error("Current password is incorrect or new password is too short.")

st.divider()
st.caption("Zaara World • Company Management System • Internal business use")
