"""ORIS — Orion Insight | CLI Runner (untuk lokal). Jalankan: python main.py"""
import asyncio, sys
from datetime import datetime
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.rule import Rule
from rich.markdown import Markdown

from agent.core import run_with_fallback

console    = Console()
OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)

LOGO = """  ██████╗ ██████╗ ██╗███████╗
 ██╔═══██╗██╔══██╗██║██╔════╝
 ██║   ██║██████╔╝██║███████╗
 ██║   ██║██╔══██╗██║╚════██║
 ╚██████╔╝██║  ██║██║███████║"""

def banner():
    console.print(Panel(f"[bold cyan]{LOGO}[/bold cyan]\n  [white]Orion Insight — Riset Saham IDX[/white]\n  [dim]CLI Mode · Powered by OpenRouter[/dim]", border_style="cyan", padding=(0,2)))

def menu():
    console.print("\n[bold]Mode:[/bold]")
    console.print("  [cyan]1[/cyan]. Laporan Lengkap  [cyan]2[/cyan]. Riset Cepat  [cyan]3[/cyan]. Banding  [cyan]4[/cyan]. Sektor  [cyan]q[/cyan]. Keluar\n")

async def full_report(kode: str):
    console.print(f"\n[dim]🔍 ORIS Researcher menganalisa {kode.upper()}...[/dim]")
    with console.status("[cyan]ORIS Researcher...[/cyan]", spinner="dots"):
        res = await run_with_fallback(
            f"Analisa lengkap fundamental + teknikal untuk {kode.upper()}. Gunakan semua tools.",
            agent_type="researcher"
        )
    
    console.print("[dim]✍️  ORIS Writer menyusun laporan...[/dim]")
    with console.status("[cyan]ORIS Writer...[/cyan]", spinner="dots"):
        report = await run_with_fallback(
            f"Tulis laporan analisa saham profesional berdasarkan:\n\n{res.final_output}",
            agent_type="writer"
        )
    
    text = report.final_output
    console.print(Rule(f"[bold cyan]ORIS: {kode.upper()}[/bold cyan]"))
    console.print(Markdown(text))
    
    fname = OUTPUT_DIR / f"ORIS_{kode.upper()}_{datetime.now().strftime('%Y%m%d_%H%M')}.md"
    fname.write_text(text, encoding="utf-8")
    console.print(f"[green]✅ Disimpan: {fname}[/green]")

async def quick_run(query: str):
    with console.status("[cyan]Menganalisa...[/cyan]", spinner="dots"):
        res = await run_with_fallback(query, agent_type="researcher")
    console.print(Panel(res.final_output, title="[cyan]ORIS Researcher[/cyan]", border_style="cyan"))

async def main():
    banner()
    while True:
        menu()
        c = Prompt.ask("[bold]Pilihan[/bold]", choices=["1","2","3","4","q"])
        if c == "q": 
            console.print("[dim]Sampai jumpa! 🌟[/dim]")
            break
        
        elif c == "1":
            kode = Prompt.ask("[green]Kode saham[/green]").strip()
            await full_report(kode)
            
        elif c == "2":
            q = Prompt.ask("[green]Pertanyaan[/green]").strip()
            await quick_run(q)
            
        elif c == "3":
            kode_list = Prompt.ask("[green]Kode (pisah koma)[/green]").strip()
            await quick_run(f"Bandingkan saham berikut dan tentukan yang paling menarik: {kode_list}")
            
        elif c == "4":
            s = Prompt.ask("[green]Sektor[/green]").strip()
            await quick_run(f"Rekomendasikan 2-3 saham terbaik di sektor {s} saat ini beserta alasan dan data teknikalnya.")
        
        console.print()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
    except Exception as e:
        console.print(f"[red]❌ Error: {e}[/red]")
