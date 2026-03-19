# Bookstore_BMS_App.py
from flask import Flask, jsonify, render_template_string
import random, uuid, threading, time
from owlready2 import get_ontology, Thing, DataProperty, ObjectProperty

# -----------------------------
# Ontology Setup
# -----------------------------
onto = get_ontology("http://example.org/bookstore.owl")

with onto:
    class Book(Thing): pass
    class Customer(Thing): pass
    class Employee(Thing): pass
    class Inventory(Thing): pass
    # FIX 1: Removed unused `Order` class (was causing "defined but never used" warning)

    # Data properties
    class hasAuthor(DataProperty): pass
    hasAuthor.domain = [Book]
    hasAuthor.range = [str]

    class hasGenre(DataProperty): pass
    hasGenre.domain = [Book]
    hasGenre.range = [str]

    class hasPrice(DataProperty): pass
    hasPrice.domain = [Book]
    hasPrice.range = [float]

    class availableQuantity(DataProperty): pass
    availableQuantity.domain = [Inventory]
    availableQuantity.range = [int]

    # Object properties
    class purchases(ObjectProperty): pass
    purchases.domain = [Customer]
    purchases.range = [Book]

    class worksAt(ObjectProperty): pass
    worksAt.domain = [Employee]
    worksAt.range = [Inventory]

    class itemOfBook(ObjectProperty): pass
    itemOfBook.domain = [Inventory]
    itemOfBook.range = [Book]

# -----------------------------
# Book, Inventory, Customers, Employees
# -----------------------------
book_list = [
    {"title": "Deep Learning Basics", "author": "A. Researcher", "genre": "AI",         "price": 45.0, "qty": 5},
    {"title": "Practical Python",     "author": "B. Coder",      "genre": "Programming","price": 30.0, "qty": 8},
    {"title": "Data Structures",      "author": "C. Algo",       "genre": "CS",         "price": 25.0, "qty": 3},
    {"title": "Design Patterns",      "author": "D. Architect",  "genre": "Software",   "price": 40.0, "qty": 2},
]

books = []
inventory_items = []

for b in book_list:
    book_i = Book(b["title"].replace(" ", "_"))
    book_i.hasAuthor = [b["author"]]
    book_i.hasGenre = [b["genre"]]
    book_i.hasPrice = [b["price"]]
    inv_i = Inventory("inv_" + str(uuid.uuid4())[:8])
    inv_i.itemOfBook = [book_i]
    inv_i.availableQuantity = [b["qty"]]
    books.append(book_i)
    inventory_items.append(inv_i)

customers = [Customer(f"cust_{i}") for i in range(5)]
for c in customers:
    c.purchases = []

employees = [Employee(f"emp_{i}") for i in range(2)]
# FIX 2: Assign worksAt for employees (was defined in ontology but never used)
for e in employees:
    e.worksAt = inventory_items

messages = []
purchase_events = []
employee_events = []
RUNNING = False
# FIX 3: Add a threading lock to protect shared state from race conditions
_lock = threading.Lock()

# -----------------------------
# Python Agent Classes
# -----------------------------
class BookAgent:
    def __init__(self, book_individual, inventory_individual):
        self.book_individual = book_individual
        self.inventory_individual = inventory_individual
        self.total_sold = 0

    @property
    def title(self):
        return self.book_individual.name

    @property
    def qty(self):
        return self.inventory_individual.availableQuantity[0]

    # FIX 4: owlready2 property lists don't support index assignment (list[0] -= 1).
    # Must replace the whole list instead.
    def reduce_stock(self, amount=1):
        current = self.inventory_individual.availableQuantity[0]
        if current >= amount:
            self.inventory_individual.availableQuantity = [current - amount]
            self.total_sold += amount
            return True
        return False

    def restock(self, amount=5):
        current = self.inventory_individual.availableQuantity[0]
        self.inventory_individual.availableQuantity = [current + amount]


class CustomerAgent:
    def __init__(self, individual):
        self.individual = individual
        self.total_purchases = 0

    def browse_and_buy(self, book_agents):
        available_books = [b for b in book_agents if b.qty > 0]
        if not available_books:
            return None
        book = random.choice(available_books)
        if book.reduce_stock():
            self.individual.purchases.append(book.book_individual)
            self.total_purchases += 1
            return book
        return None


class EmployeeAgent:
    def __init__(self, individual):
        self.individual = individual
        self.total_restocks = 0

    def restock_books(self, book_agents, threshold=2, amount=5):
        restocked = []
        for b in book_agents:
            if b.qty < threshold:
                b.restock(amount)
                self.total_restocks += 1
                restocked.append(b)
        return restocked


# Link ontology to Python agents
book_agents = [BookAgent(b, inv) for b, inv in zip(books, inventory_items)]
customer_agents = [CustomerAgent(c) for c in customers]
employee_agents = [EmployeeAgent(e) for e in employees]

# -----------------------------
# Simulation Functions
# -----------------------------
def simulation_step():
    global purchase_events, employee_events
    step_purchase_events = []
    step_employee_events = []
    step_messages = []

    # Customers buy books
    for cust in customer_agents:
        book = cust.browse_and_buy(book_agents)
        if book:
            step_messages.append(f"{cust.individual.name} purchased {book.title}")
            step_purchase_events.append({"customer": cust.individual.name, "book": book.title})

    # Employees restock books
    for emp in employee_agents:
        restocked_books = emp.restock_books(book_agents)
        for b in restocked_books:
            step_messages.append(f"{emp.individual.name} restocked {b.title} (+5)")
            step_employee_events.append({"employee": emp.individual.name, "book": b.title})

    # FIX 5: Use lock when writing to shared state to prevent race conditions
    with _lock:
        purchase_events = step_purchase_events
        employee_events = step_employee_events
        messages.extend(step_messages)
        if len(messages) > 100:
            messages[:] = messages[-100:]

    return step_messages


def simulation_loop():
    # FIX 6: Declare `global RUNNING` so the loop reads the correct global flag
    global RUNNING
    while RUNNING:
        simulation_step()
        time.sleep(1)


# -----------------------------
# Flask App and HTML UI
# -----------------------------
app = Flask(__name__)

HTML_TEMPLATE = """
<!doctype html>
<html>
<head>
<title>Bookstore MAS Simulation</title>
<style>
body { font-family: Arial; margin: 0; padding: 0; background: #f5f5f5; }
header { background: #007bff; color: white; padding: 15px; text-align: center; font-size: 24px; }
nav { background: #343a40; padding: 10px; display: flex; justify-content: center; }
nav a { color: white; margin: 0 15px; text-decoration: none; font-weight: bold; }
nav a:hover { text-decoration: underline; }
.container { display: grid; grid-template-columns: 1fr 1fr; grid-gap: 20px; padding: 20px; }
.section { background: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
button { margin: 5px; padding: 8px 12px; font-size: 14px; cursor: pointer; border-radius: 5px; border: none; background: #28a745; color: white; }
button:hover { background: #218838; }
.low-stock { background-color: #f8d7da; }
.sufficient-stock { background-color: #d4edda; }
.bar-container { display: flex; height: 20px; margin: 5px 0; }
.bar { height: 100%; background-color: #4caf50; text-align: right; padding-right: 5px; color: white; }
.message-area { height: 200px; overflow-y: auto; border: 1px solid #aaa; padding: 5px; background: #f9f9f9; }
.agent-activity { position: relative; height: 150px; border: 1px solid #aaa; margin: 10px 0; background: #eef; border-radius: 8px; }
.agent { position: absolute; width: 30px; height: 30px; border-radius: 50%; text-align:center; line-height:30px; font-size:14px; color:white; transition: all 1s; }
.book { position: absolute; width: 80px; height: 30px; background: #4caf50; color: white; text-align:center; line-height:30px; top: 50px; border-radius: 5px; }
</style>
<script>
// FIX 7: Renamed JS variable from RUNNING to simRunning to avoid confusion with Python global
let simRunning = false;

function step() { fetch('/step').then(update); }
function startSim() { fetch('/start').then(()=>{ simRunning = true; }); }
function stopSim()  { fetch('/stop').then(()=>{ simRunning = false; }); }
function resetSim() { fetch('/reset').then(update); }

function update() {
    fetch('/status').then(r=>r.json()).then(data=>{
        // Inventory Table
        let inv = "<table><tr><th>Title</th><th>Qty</th><th>Price</th></tr>";
        data.inventory.forEach(b=>{
            let cls = b.qty < 2 ? 'low-stock' : 'sufficient-stock';
            inv += `<tr class="${cls}"><td>${b.title}</td><td>${b.qty}</td><td>${b.price}</td></tr>`;
        });
        inv += "</table>";
        document.getElementById('inventory-table').innerHTML = inv;

        // Inventory Chart
        let chart = '';
        data.inventory.forEach(b=>{
            let width = b.qty * 20;
            chart += `<div>${b.title}</div><div class="bar-container"><div class="bar" style="width:${width}px">${b.qty}</div></div>`;
        });
        document.getElementById('inventory-chart').innerHTML = chart;

        // Agent Activity
        const agentContainer = document.getElementById('agent-activity');
        agentContainer.innerHTML = '';
        if(simRunning){
            data.inventory.forEach((b,i)=>{
                let bookDiv = document.createElement('div');
                bookDiv.className = 'book';
                bookDiv.style.left = (50 + i*100) + 'px';
                bookDiv.style.top = '50px';
                bookDiv.innerText = b.title;
                agentContainer.appendChild(bookDiv);
            });

            data.purchase_events.forEach((e,i)=>{
                let custDiv = document.createElement('div');
                custDiv.className = 'agent';
                custDiv.style.left = '10px';
                custDiv.style.top = (i*40+100)+'px';
                custDiv.style.background = '#ff9800';
                custDiv.innerText = e.customer;
                agentContainer.appendChild(custDiv);

                let bookDivs = Array.from(agentContainer.getElementsByClassName('book'));
                let targetBook = bookDivs.find(bd => bd.innerText === e.book);
                if(targetBook){
                    setTimeout(()=>{ custDiv.style.left = targetBook.style.left; custDiv.style.top='80px'; }, 100);
                }
            });

            data.employee_events.forEach((e,i)=>{
                let empDiv = document.createElement('div');
                empDiv.className = 'agent';
                empDiv.style.left = '400px';
                empDiv.style.top = (i*40+10)+'px';
                empDiv.style.background = '#2196F3';
                empDiv.innerText = e.employee;
                agentContainer.appendChild(empDiv);

                let bookDivs = Array.from(agentContainer.getElementsByClassName('book'));
                let targetBook = bookDivs.find(bd => bd.innerText === e.book);
                if(targetBook){
                    setTimeout(()=>{ empDiv.style.left = targetBook.style.left; empDiv.style.top='20px'; }, 100);
                }
            });
        }

        // Messages
        document.getElementById('messages').innerHTML = data.messages.join("<br>");

        // Summary Charts
        let summary_html = "<h4>Customer Purchases</h4>";
        for(let k in data.customer_summary){
            let val = data.customer_summary[k]*10;
            summary_html += `<div>${k}</div><div class="bar-container"><div class="bar" style="width:${val}px">${data.customer_summary[k]}</div></div>`;
        }
        summary_html += "<h4>Employee Restocks</h4>";
        for(let k in data.employee_summary){
            let val = data.employee_summary[k]*10;
            summary_html += `<div>${k}</div><div class="bar-container"><div class="bar" style="width:${val}px;background:#2196F3">${data.employee_summary[k]}</div></div>`;
        }
        summary_html += "<h4>Books Sold</h4>";
        for(let k in data.book_summary){
            let val = data.book_summary[k]*10;
            summary_html += `<div>${k}</div><div class="bar-container"><div class="bar" style="width:${val}px;background:#FF5722">${data.book_summary[k]}</div></div>`;
        }
        document.getElementById('summary-charts').innerHTML = summary_html;
    });
}

setInterval(update, 2000);
</script>
</head>
<body>
<header>Bookstore MAS Simulation</header>
<nav>
<a href="#" onclick="document.getElementById('home').style.display='block';document.getElementById('summary').style.display='none';">Home</a>
<a href="#" onclick="document.getElementById('home').style.display='none';document.getElementById('summary').style.display='block';">Summary</a>
</nav>

<div id="home">
<div style="text-align:center; margin: 10px;">
  <!-- FIX 8: Updated onclick handlers to match renamed JS functions -->
  <button onclick="step()">Step</button>
  <button onclick="startSim()">Start Auto Run</button>
  <button onclick="stopSim()">Stop</button>
  <button onclick="resetSim()">Reset</button>
</div>

<div class="container">
    <div class="section">
        <h3>Inventory Table</h3>
        <div id="inventory-table"></div>
    </div>
    <div class="section">
        <h3>Inventory Chart</h3>
        <div id="inventory-chart"></div>
    </div>
    <div class="section" style="grid-column: span 2;">
        <h3>Agent Activity</h3>
        <div id="agent-activity" class="agent-activity"></div>
    </div>
    <div class="section" style="grid-column: span 2;">
        <h3>Messages</h3>
        <div id="messages" class="message-area"></div>
    </div>
</div>
</div>

<div id="summary" style="display:none;">
    <div class="container">
        <div class="section" style="grid-column: span 2;">
            <h3>Summary Charts</h3>
            <div id="summary-charts"></div>
        </div>
    </div>
</div>
</body>
</html>
"""

# -----------------------------
# Flask Routes
# -----------------------------
@app.route("/")
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route("/step")
def step_route():
    simulation_step()
    return jsonify({"status": "ok"})

@app.route("/start")
def start_route():
    global RUNNING
    if not RUNNING:
        RUNNING = True
        threading.Thread(target=simulation_loop, daemon=True).start()
    return jsonify({"status": "running"})

@app.route("/stop")
def stop_route():
    global RUNNING
    RUNNING = False
    return jsonify({"status": "stopped"})

@app.route("/reset")
def reset_route():
    global messages, purchase_events, employee_events
    # FIX 9: Use full list replacement instead of index assignment for owlready2 properties
    for inv in inventory_items:
        inv.availableQuantity = [5]
    for b in book_agents:
        b.total_sold = 0
    for c in customer_agents:
        # FIX 10: owlready2 property lists don't have .clear() — reassign to empty list
        c.individual.purchases = []
        c.total_purchases = 0
    for e in employee_agents:
        e.total_restocks = 0
    with _lock:
        messages.clear()
        purchase_events.clear()
        employee_events.clear()
    return jsonify({"status": "reset"})

@app.route("/status")
def status_route():
    with _lock:
        inv_list = [
            {"title": b.book_individual.name, "qty": b.qty, "price": b.book_individual.hasPrice[0]}
            for b in book_agents
        ]
        customer_summary = {c.individual.name: c.total_purchases for c in customer_agents}
        employee_summary = {e.individual.name: e.total_restocks for e in employee_agents}
        book_summary     = {b.book_individual.name: b.total_sold for b in book_agents}
        current_messages      = list(messages)
        current_purchases     = list(purchase_events)
        current_emp_events    = list(employee_events)

    return jsonify({
        "inventory":        inv_list,
        "messages":         current_messages,
        "purchase_events":  current_purchases,
        "employee_events":  current_emp_events,
        "customer_summary": customer_summary,
        "employee_summary": employee_summary,
        "book_summary":     book_summary,
    })

# -----------------------------
# Run App
# -----------------------------
if __name__ == "__main__":
    app.run(debug=True)