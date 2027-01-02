import tkinter as tk
import time as tm
import threading as thrd
import ipaddr as ip
import cpuinfo as cpu
import weather as wthr
import battery as batt
import aht10sense as sense1
import si7021sense as sense2
import mpl3115sense as sense3
import pihatsense as sense4
#import matplotgraph as plot
import simplegraph as plot
import repository as repo
import options as opt
import profile as prof  #colors & fonts of the panels (our profile.py)
import subprocess as proc
import sys
import os
import queue
import datetime as dt

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

LCD_SIZE = opt.LCD_SIZE
FULL_SCREEN = opt.FULL_SCREEN

exit = False
infoWin = False
wthr_count = 0
wthr_refresh = False  # weather thread: fetch now (location/language changed)
wthr_pressure = 1013  #for set MPL3115 sea pressure
sense_need_update=False

USE_PI_SENSE_HAT = repo.USE_PI_SENSE_HAT

lang = opt.LANG

monthLst = ['January','February','March','April','May','June','July','August','September','October','November','December']
monthLst_gr=['Ιανουάριος','Φεβρουάριος','Μάρτιος','Απρίλιος','Μάιος','Ιούνιος','Ιούλιος','Αύγουστος','Σεπτέμβριος','Οκτώβριος','Νοέμβριος','Δεκέμβριος']
weekLst = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
weekLst_gr = ['Δευτέρα','Τρίτη','Τετάρτη','Πέμπτη','Παρασκευή','Σάββατο','Κυριακή']

today_lst = ['(Today)','(Σήμερα)']
tomorrow_lst = ['(Tomorrow)','(Αύριο)']
temper_lst = ['Temperature','Θερμοκρασία']
feel_lst = ['Feels Like','Αίσθηση']
humidity_lst = ['Humidity','Υγρασία']       
pressure_lst = ['Pressure','Πίεση']
altitude_lst = ['Altitude','Υψόμετρο']
wind_lst = ['Wind','Άνεμος']


def get_month(date):    
    if lang==opt.EN:
        return monthLst[date-1]
    else:
        return monthLst_gr[date-1]

def get_weekDay(wday):
    if lang==opt.EN:
        return weekLst[wday]
    else:
        return weekLst_gr[wday]      

def get_windDir(deg):
    # meteorological degrees: direction the wind blows from, 0=N, 90=E
    try:
        idx = int(((float(deg) + 22.5) % 360) // 45)
    except (TypeError, ValueError):
        return "?"
    if lang==opt.EN:
        return ["N","NE","E","SE","S","SW","W","NW"][idx]
    else:
        return ["Β","ΒΑ","Α","ΝΑ","Ν","ΝΔ","Δ","ΒΔ"][idx]


icon_map_day = {200:14,201:14,202:14,210:15,211:15,212:15,221:15,230:14,231:14,232:14,
                300:12,301:12,310:12,302:10,311:10,312:10,313:10,314:10,321:10,
                500:12,501:10,520:11,502:10,503:11,521:11,504:25,522:25,531:25,511:20,
                611:20,613:20,615:20,616:20,601:24,600:24,612:24,620:18,602:16,621:17,622:17,
                701:9,711:9,721:9,731:9,741:9,751:9,761:9,762:9,771:9,781:14,
                800:2,801:3,802:4,803:6,804:7}
icon_night_map = {15:33,13:32,19:35,24:34,3:27,4:28,6:30,2:26}
ICON_UNKNOWN = 1  # weather id not in icon_map_day (e.g. Meteosource Id=0)


def bind_tree(widget, event, callback):
    widget.bind(event, callback)
    for child in widget.children.values():
        bind_tree(child, event, callback)


def is_open(win):
    return win is not None and bool(win.winfo_exists())


def forecast_days(info):
        days=[]
        for item in info['List']:
            if item['Date'] not in days:
                days.append(item['Date'])
        return days

def forecast_find_day(info,day):
        #return [first,last) item index of the day-th date in the list
        days=forecast_days(info)
        day=max(0,min(day,len(days)-1))
        idx=[x for x,item in enumerate(info['List']) if item['Date']==days[day]]
        return [idx[0],idx[-1]+1]

#keyboard: Tk key name -> key
KEYS = {'Up':'up', 'Down':'down', 'Left':'left', 'Right':'right', 'Return':'enter', 'KP_Enter':'enter',
        'KP_Up':'up', 'KP_Down':'down', 'KP_Left':'left', 'KP_Right':'right',
        '1':'1', '2':'2', '3':'3', 'KP_1':'1', 'KP_2':'2', 'KP_3':'3'}
SELECT_TIME = 30  #sec without a key, then the selected panel is deselected
FORECAST_TIME = 30  #sec, then the forecast closes (a day change starts it again)


#======== Gui Class =========
class Gui:
     def __init__(self):
        self.root = tk.Tk()
        self.root.title("raspi play v0.1")
        self.root.geometry(LCD_SIZE+'+0+0')
        opt.full_screen(self.root)
        self.root.config(cursor='cross')
        prof.load(self.root)  #before the panels are built
        self.nightTime=False
        self.IPInfoFrm=None
        self.SensorFrm=None
        self.sense_id=-1        
        self.wthrFrm_on=True
        self.frcst_tmout=None
        self.smlimg = [None,None,None,None,None,None,None,None]
        self.frcst_loading=False
        self.pnlBtnId = None
        self.gui_queue = queue.Queue()
        self.root.protocol("WM_DELETE_WINDOW", self.btn_exit)
        self.selected = None   #panel selected with the keyboard: 'clock', 'sense', 'weather'
        self.sel_tmout = None
        self.sel_saved = {}    #widget -> its background before the selection
        self.key_busy = False
        self.popupWin = None   #open windows, they get the keys first
        self.graphWin = None
        self.optWin = None
        self.init_clock_window()
        self.init_keyboard()
        self.__process_queue()

     def __str__(self):
        """ description """
        return "Gui Class"

     #events-----------------------
     def buttonPanel_enter(self,e):
        print('Enter event!')
        self.pnlButton.configure(width=20)
        if self.pnlBtnId is not None:
            self.root.after_cancel(self.pnlBtnId)
            self.pnlBtnId = None

     def buttonPanel_hide(self):
        print('Hide panel!')
        self.pnlButton.configure(width=4)
        self.pnlBtnId = None

     def buttonPanel_leave(self,e):
        print('Leave event!')
        #leaving through a button gives two Leave events (button, frame): keep one timer
        if self.pnlBtnId is not None:
            self.root.after_cancel(self.pnlBtnId)
        self.pnlBtnId = self.root.after(1000,self.buttonPanel_hide)
        #self.pnlButton.configure(width=4)

     def clockPanel_dblClick(self,e):
        #print('Clock click! :%s' % e.widget)
        #self.__info_window('Clock click!')
        waitWin = opt.wait_msg('Wait Load Graph ..')
        self.graph_window(waitWin)

     def sensePanel_dblClick(self,e):
        #print('Info click! :%s' % e.widget)
        #self.__info_window('Info click!')
        self.sensePanel_nextShow()

     def weatherPanel_dblClick(self,e):
        #print('Weather click! :%s' % e.widget)
        #self.__info_window('Weather click!')       
        self.weatherPanel_change()

     def key1_press(self):
        print('Key1 press!')     
        #self.__info_window('Key1 press!')
        self.post(self.__info_window,'Key1 press!')
        #self.root.after(10,self.radio_play)

     def key2_press(self):
        print('Key2 press!')
        #self.__info_window('Key2 press!')
        #self.root.after(10,self.__info_window,'Key2 press!')
        self.post(self.option_window)

     def key3_press(self):
        print('Key3 press! - Exit')
        #self.btn_exit()
        self.post(self.btn_exit)

     #keyboard---------------------
     def init_keyboard(self):
        self.keyWin = opt.keyboard_window(self.root)
        if self.keyWin is not self.root:
            self.keyWin.protocol("WM_DELETE_WINDOW", self.btn_exit)
            #a touch on our frameless windows brings the keyboard back from an other program
            self.root.bind_all('<Button-1>', lambda e: self.take_keyboard(), add='+')
        self.root.bind_all('<Key>', self.on_key)
        self.root.after(500, self.take_keyboard)

     def take_keyboard(self):
        if not exit and not is_open(self.optWin):  #the options form has its own focus
            self.keyWin.focus_force()

     #a window was closed, keys go to the main window again
     def on_close(self,win,func):
        def closed(event):
            if event.widget is win and not exit:
                self.root.after_idle(func)
        win.bind('<Destroy>', closed)

     def on_key(self,e):
        key = KEYS.get(e.keysym)
        if key is None or is_open(self.optWin):  #the options form handles its keys (optionform.py)
            return
        if self.key_busy:  #pressed while the last key still works (a Tk update() inside it)
            return
        self.key_busy = True
        try:
            self.key_action(key)
        finally:
            self.key_busy = False

     def key_action(self,key):
        if is_open(self.popupWin):
            if key=='enter':
                self.popupWin.destroy()  #its Ok button
        elif key in ('1','2','3'):
            if self.selected:
                self.select_panel(self.selected)  #restart the time
            {'1':self.key1_press, '2':self.key2_press, '3':self.key3_press}[key]()
        elif is_open(self.graphWin):
            plot.key_press(key)
        elif self.selected is None:
            self.select_panel('clock')  #the first key only selects
        elif key=='enter':
            self.select_panel(self.selected)
            {'clock':self.clockPanel_dblClick, 'sense':self.sensePanel_dblClick,
             'weather':self.weatherPanel_dblClick}[self.selected](None)
        elif self.selected=='weather' and not self.wthrFrm_on and key in ('left','right'):
            self.select_panel('weather')
            self.forcast_next_event(key=='right')  #like a tap on the first/last icon
        else:
            #next: down, right / previous: up, left (the forecast hides the sense panel)
            order = ['clock','sense','weather'] if self.wthrFrm_on else ['clock','weather']
            step = 1 if key in ('down','right') else -1
            self.select_panel(order[(order.index(self.selected)+step) % len(order)])

     #select a panel (None: deselect) and (re)start the deselect time
     def select_panel(self,name):
        if self.sel_tmout is not None:
            self.root.after_cancel(self.sel_tmout)
            self.sel_tmout = None
        if name != self.selected:
            for widget,bg in self.sel_saved.items():
                if widget.winfo_exists():
                    widget.config(bg=bg)
            self.sel_saved = {}
            self.selected = name
            self.paint_selected()
        if name is not None:
            self.sel_tmout = self.root.after(SELECT_TIME*1000, self.select_panel, None)

     #selection background on the selected panel, again when its widgets are built new
     def paint_selected(self):
        if self.selected is None:
            return
        self.sel_saved = {w:bg for w,bg in self.sel_saved.items() if w.winfo_exists()}
        sel_bg = prof.panel('select')['bg']
        def paint(parent):
            for widget in parent.winfo_children():
                if widget not in self.sel_saved:
                    self.sel_saved[widget] = widget.cget('bg')
                    widget.config(bg=sel_bg)
                paint(widget)
        paint({'clock':self.pnlClock, 'sense':self.pnlSenseInfo, 'weather':self.weatherFrm}[self.selected])

    #-----------------------------
     #thread safe: queue func to run in the Tk main thread
     def post(self,func,*args):
        self.gui_queue.put((func,args))

     def __process_queue(self):
        #reschedule first, a posted func may block in a modal window
        if not exit:
            self.root.after(100,self.__process_queue)
        while True:
            try:
                func,args = self.gui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                func(*args)
            except Exception as e:
                print('gui update fail:',e)

     def run(self):
        self.root.mainloop()

     def __set_modal(self,win): #'__' means private
        win.wait_visibility()
        win.grab_set()
        win.wait_window()
        win.grab_release()        

     def __info_window(self,info):
         global infoWin
         if infoWin:
            return
         infoWin=True
         win=tk.Toplevel(bg="green")
         self.popupWin=win  #Enter closes it
         opt.center_form(win, 220, 80)
         win.overrideredirect(1)
         bg_col="yellow green"
         frm=tk.Frame(win, bg=bg_col, relief=tk.GROOVE, borderwidth=2)
         tk.Label(frm,text=info, bg=bg_col, font='bold').pack(side=tk.TOP)
         tk.Button(frm,text="Ok", command=win.destroy).place(relx=0.5, rely=0.6, relheight=0.4, relwidth=0.5, anchor=tk.CENTER)
         frm.pack(padx=5, pady=5, fill=tk.BOTH, expand=tk.YES)
         tmout=self.root.after(10000, win.destroy)
         self.__set_modal(win)
         self.root.after_cancel(tmout)
         infoWin=False
         
     def radio_play(self):
         rel_radio_path='/../radioPlayer'
         path = BASE_DIR+rel_radio_path
         sys.path.insert(0,path)
         try:
            from radioplayer import radio_player
            radio_player(rel_radio_path)
         except:
            print('fail run radio_player')
            return   
         

     def graph_window(self,waitWin):
         waitWin.update()
         win=tk.Toplevel()
         opt.place_on_main(win)
         opt.full_screen(win)
         self.graphWin=win
         plot.draw_form(win,waitWin)
         self.on_close(win,self.take_keyboard)

     def option_window(self):
        try:
            import optionform as optform  #needs Pmw, import here so only key 2 fails without it
        except ImportError as e:
            print('fail open options form:', e)
            return
        if is_open(self.optWin):
            return
        win=tk.Toplevel()
        self.optWin=win
        opt.place_on_main(win)
        opt.full_screen(win)
        optform.draw_form(win)
        #apply the new settings when the form closes
        old_loc=opt.get_location()
        def closed():
            self.take_keyboard()
            self.options_changed(old_loc)
        self.on_close(win,closed)

     #settings of the options form, applied without restart
     def options_changed(self,old_loc):
        global lang,wthr_refresh
        enabled={1:opt.SENSE1_EN, 2:opt.SENSE2_EN, 3:opt.SENSE3_EN}
        if self.sense_id in enabled and not enabled[self.sense_id]:
            self.sensePanel_nextShow()  #the sensor on screen was disabled
        if opt.LANG!=lang:
            lang=opt.LANG
            for lbl,txt_lst in self.wthr_lang_lbls:
                lbl.config(text=txt_lst[lang])
            self.sensePanel_redraw()
            wthr_refresh=True  #weather description in the new language
        if opt.get_location()!=old_loc:
            wthr_refresh=True
        self.wthr_place_show()

     #place in the weather panel only with options SHOW_PLACE, hidden its row takes no space
     def wthr_place_show(self):
        if opt.SHOW_PLACE:
            self.wthr_place.grid()
        else:
            self.wthr_place.grid_remove()  #keeps the grid options for grid()

     #build the shown sensor panel again (texts in the new language)
     def sensePanel_redraw(self):
        global sense_need_update
        if self.SensorFrm is None:
            return
        self.SensorFrm.destroy()
        self.senseInfo_panel(self.pnlSenseInfo)
        bind_tree(self.SensorFrm,'<Button-1>',self.sensePanel_dblClick)
        sense_need_update=True
        self.paint_selected()

     def update_clock(self,time):
        time_part = time.split(":")
        main_time = time_part[0]+":"+time_part[1]
        sec_time = ":"+time_part[2]        
        self.clkMain_lbl.config(text=main_time)
        self.clkSec_lbl.config(text=sec_time)
        h_time = int(time_part[0])
        if (h_time>=20) or (h_time<=6):
            self.nightTime=True
        else:
            self.nightTime=False


     def update_date(self,date):
        date_part = date.split("/")
        self.dateMonth_lbl.config(text=get_month(int(date_part[1])))
        self.dateDay_lbl.config(text=date_part[0])
        self.dateYear_lbl.config(text=date_part[2])
        self.dateWeek_lbl.config(text=get_weekDay(int(date_part[3])))

     def update_ethIp(self,IpAddr):
         if not self.cpuinfo_active():
            return  #posted before the panel closed
         self.ethIp.config(text=IpAddr)

     def update_wanIp(self,IpAddr):
         if not self.cpuinfo_active():
            return  #posted before the panel closed
         self.wanIp.config(text=IpAddr)

     def update_wifiName(self,ssid):
         if not self.cpuinfo_active():
            return  #posted before the panel closed
         if len(ssid)>12:
             ssid=ssid[:11]+'…'  #keep it in the 100 px panel
         self.wifiName.config(text=ssid)

     def update_cpu(self,usage,temper):
         if not self.cpuinfo_active():
            return  #posted before the panel closed
         if usage != '':
            self.cpuUsage.config(text='{} %'.format(usage))
         else:
            self.cpuUsage.config(text='')
         self.cpuTemp.config(text='{}'.format(temper))

     def update_battery(self,percent,current):
         if not self.cpuinfo_active():
            return  #posted before the panel closed
         if percent!=0:
            self.Batt.config(text='{:4.1f} %'.format(percent))
            self.Curr.config(text='{:5.3f} A'.format(current))
         else:
            self.Batt.config(text='')
            self.Curr.config(text='')
                
         

     def update_weather(self,info):
          if info['Error']=='':               
               self.wthr_temper.config(text='{:.1f}'.format(info['Temper']))
               self.wthr_descript.config(text=info['Descript'])
               self.wthr_place.config(text=info['Place'])
               self.wthr_like.config(text='{:.1f}°C'.format(info['Like']))
               self.wthr_humid.config(text='{} %'.format(info['Humidity']))
               self.wthr_press.config(text='{} hPa'.format(info['Pressure']))
               self.wthr_wind.config(text='{} m/s'.format(info['Wind']))
               self.wthr_windDir.config(text=get_windDir(info['WindDeg']))
               self.wthr_id.config(text='{}-{}'.format(info['Id'],info['Clouds']))
               self.wthr_count.config(text=wthr_count)
               icon_num=icon_map_day.get(info['Id'],ICON_UNKNOWN)
               if self.nightTime :
                  if icon_num in icon_night_map.keys():
                     icon_num=icon_night_map[icon_num]
               icon_file=os.path.join(BASE_DIR,'icons',str(icon_num)+'.png')
               self.img=tk.PhotoImage(file=icon_file)
               self.wthr_image.config(image=self.img)


     def update_sensor(self,info):
        print('update_sensor...')
        if not self.senseinfo_active():
            return
        if not info:
            return  #not read yet
        sense_txt='SENSOR '+str(self.sense_id)
        self.room_sensor.config(text=sense_txt)
        #the drivers return zeros when the sensor is missing or fails: show no reading
        if self.sense_id==3:
            temper=info['Pressure_Temper'] if USE_PI_SENSE_HAT else info['Temperature']
            has_press=info['Pressure']>0
            has_temper=has_press or temper!=0
            self.room_press.config(text='{:.1f} hPa'.format(info['Pressure']) if has_press else '----.- hPa')
            self.room_altit.config(text='{:.1f} m'.format(info['Altitude']) if has_press else '- m')
        else:
            temper=info['Temperature']
            has_temper=temper!=0 or info['Humidity']!=0
            self.room_humid.config(text='{:.1f} %'.format(info['Humidity']) if has_temper else '--%')
        self.room_temper.config(text='{:.1f}'.format(temper) if has_temper else '--.-')


     def btn_exit(self):
        global exit  
        exit=True
        try:
            self.root.destroy()
        except Exception:
            pass


     def keys_panel(self,parent):
        pnl_bt_col = "pink"
        tk.Button(parent,text="1", bg=pnl_bt_col, command=self.key1_press).pack(side=tk.TOP, expand=tk.YES) #Button.width: in text size
        tk.Button(parent,text="2", bg=pnl_bt_col, command=self.key2_press).pack(side=tk.TOP, expand=tk.YES)
        tk.Button(parent,text="3", bg=pnl_bt_col, command=self.key3_press).pack(side=tk.TOP, expand=tk.YES)


     #-----------------------------------------------------------------------------
     #-----------------------------------------------------------------------------
     def clock_panel(self,parent):
        #--panel datetime
        pf = prof.panel('clock')
        datetm_bg = pf['bg']
        datetmfrm = tk.Frame(parent, bg=datetm_bg)
        #--panel clock        
        clk_fg = pf['time_fg']
        clkFrm = tk.Frame(datetmfrm, bg=datetm_bg, height=70)
        self.clkMain_lbl = tk.Label(clkFrm, text="00:00", fg=clk_fg, bg=datetm_bg, font=pf['time_font'])
        self.clkMain_lbl.pack(side=tk.LEFT)
        self.clkSec_lbl = tk.Label(clkFrm, text=":00", fg=clk_fg, bg=datetm_bg, font=pf['seconds_font'])
        self.clkSec_lbl.pack(side=tk.LEFT, anchor=tk.S)
        clkFrm.pack(side=tk.TOP, fill=tk.X)
        clkFrm.pack_propagate(False) #enable Frame height=70
        #--panel date        
        date_fg = pf['date_fg']
        dateFrm = tk.Frame(datetmfrm, bg=datetm_bg, height=40)
        self.dateDay_lbl = tk.Label(dateFrm, text="01", fg=date_fg, bg=datetm_bg, font=pf['day_font'])
        self.dateDay_lbl.pack(side=tk.LEFT)  
          #----sub panel day/month
        weekMonthFrm = tk.Frame(dateFrm, bg=datetm_bg)
        self.dateWeek_lbl = tk.Label(weekMonthFrm, text="Monday", fg=date_fg, bg=datetm_bg, font=pf['weekday_font'])
        self.dateWeek_lbl.pack(side=tk.TOP, anchor=tk.W)        
        self.dateMonth_lbl = tk.Label(weekMonthFrm, text="January", fg=date_fg, bg=datetm_bg, font=pf['month_font'])
        self.dateMonth_lbl.pack(side=tk.TOP, anchor=tk.W)
        weekMonthFrm.pack(side=tk.LEFT)
          #-------------------  
        self.dateYear_lbl = tk.Label(dateFrm, text="2024", fg=date_fg, bg=datetm_bg, font=pf['year_font'])
        self.dateYear_lbl.pack(side=tk.LEFT, anchor=tk.S)          
        dateFrm.pack(side=tk.TOP, fill=tk.X, padx=2, pady=2)
        dateFrm.pack_propagate(False) #enable Frame height=40
        #--close panel datetm
        datetmfrm.pack(side=tk.TOP, padx=self.pnlPad, pady=self.pnlPad, fill=tk.X)         


     #-----------------------------------------------------------------------------
     #-----------------------------------------------------------------------------
     def ipInfo_panel(self,parent):
        pf = prof.panel('ipinfo')
        datetm_bg = pf['bg']
        lanLblFont=pf['ip_label_font']
        lanIpFont= pf['ip_font']
        wanIPcol=pf['wan_fg']
        lanIPcol=pf['lan_fg']
        cpuLblFont=pf['label_font']
        cpuLblCol=pf['label_fg']
        cpuValFont=pf['value_font']
        cpuCol=pf['value_fg']        
        IPheight=30
        IPwidth=100
        self.IPInfoFrm = tk.Frame(parent, bg=datetm_bg)
          #-----sub panel for Lan info
        lanInfoFrm=tk.Frame(self.IPInfoFrm,bg=datetm_bg, height=IPheight, width=IPwidth)
        tk.Label(lanInfoFrm,text="Lan:", bg=datetm_bg, fg=lanIPcol, font=lanLblFont).pack(side=tk.TOP, anchor=tk.W)
        self.ethIp = tk.Label(lanInfoFrm,text="--.--.--.--", bg=datetm_bg, fg=lanIPcol, font=lanIpFont, anchor=tk.W)
        self.ethIp.pack(side=tk.TOP, anchor=tk.W)
        lanInfoFrm.pack(side=tk.TOP, anchor=tk.W)
        lanInfoFrm.pack_propagate(False)
          #-----sub panel for Wan info
        wanInfoFrm=tk.Frame(self.IPInfoFrm,bg=datetm_bg, height=IPheight, width=IPwidth)  
        wanLblFrm=tk.Frame(wanInfoFrm,bg=datetm_bg)  #'Wan:' and the Wi-Fi name right of it
        tk.Label(wanLblFrm,text="Wan:", bg=datetm_bg, fg=wanIPcol, font=lanLblFont, padx=0, borderwidth=0).pack(side=tk.LEFT, padx=(2,0))
        self.wifiName = tk.Label(wanLblFrm,text="", bg=datetm_bg, fg=pf['wifi_name_fg'], font=lanLblFont, padx=0, borderwidth=0)  #no gap after 'Wan:'
        self.wifiName.pack(side=tk.LEFT, padx=(0,2))
        wanLblFrm.pack(side=tk.TOP, anchor=tk.W)
        self.wanIp = tk.Label(wanInfoFrm,text="--.--.--.--", bg=datetm_bg, fg=wanIPcol, font=lanIpFont)
        self.wanIp.pack(side=tk.TOP, anchor=tk.W)
        wanInfoFrm.pack(side=tk.TOP, anchor=tk.W)   
        wanInfoFrm.pack_propagate(False)
          #----sub panel cpu/batt info
        cpuInfoFrm=tk.Frame(self.IPInfoFrm,bg=datetm_bg, width=IPwidth)
        for row in range(4): # 4 rows
            cpuInfoFrm.rowconfigure(row, weight=1) #resize grid height                
        tk.Label(cpuInfoFrm,text="usage", bg=datetm_bg, fg=cpuLblCol, font=cpuLblFont).grid(row=0, column=0, sticky=tk.W)
        self.cpuUsage=tk.Label(cpuInfoFrm,text="--%", bg=datetm_bg, fg=cpuCol, font=cpuValFont)
        self.cpuUsage.grid(row=0, column=1, sticky=tk.W)
        tk.Label(cpuInfoFrm,text="temper", bg=datetm_bg, fg=cpuLblCol, font=cpuLblFont).grid(row=1, column=0, sticky=tk.W)
        self.cpuTemp=tk.Label(cpuInfoFrm,text="--", bg=datetm_bg, fg=cpuCol, font=cpuValFont)
        self.cpuTemp.grid(row=1, column=1, sticky=tk.W)
        tk.Label(cpuInfoFrm,text="Batt", bg=datetm_bg, fg=cpuLblCol, font=cpuLblFont).grid(row=2, column=0, sticky=tk.W)
        self.Batt=tk.Label(cpuInfoFrm,text="--%", bg=datetm_bg, fg=cpuCol, font=cpuValFont)
        self.Batt.grid(row=2, column=1, sticky=tk.W)
        tk.Label(cpuInfoFrm,text="curr", bg=datetm_bg, fg=cpuLblCol, font=cpuLblFont).grid(row=3, column=0, sticky=tk.W)
        self.Curr=tk.Label(cpuInfoFrm,text="-.---", bg=datetm_bg, fg=cpuCol, font=cpuValFont)
        self.Curr.grid(row=3, column=1, sticky=tk.W)
        cpuInfoFrm.pack(side=tk.TOP, anchor=tk.W,pady=4)   
        cpuInfoFrm.pack_propagate(False)
        #--close panel IPinfo        
        self.IPInfoFrm.pack(side=tk.LEFT, padx=self.pnlPad, pady=self.pnlPad, fill=tk.BOTH, expand=tk.YES)        


     def senseInfo_panel(self,parent):
        pf = prof.panel('sensor')
        sense_bg = pf['bg']        
        tempLblCol= pf['label_fg']
        temperCol=pf['temper_fg']
        humidCol=pf['humid_fg']
        pressCol=pf['pressure_fg']
        altitCol=pf['altitude_fg'] 
        sense_txt='SENSOR '+str(self.sense_id)
        if self.sense_id==3:
            rows=7
        else:
            rows=5    
        self.SensorFrm = tk.Frame(parent, bg=sense_bg)
        #---SensorFrm        
        for row in range(rows):
            self.SensorFrm.rowconfigure(row, weight=1) #resize grid height
        self.room_sensor = tk.Label(self.SensorFrm,text=sense_txt, bg=sense_bg, fg=pf['title_fg'], font=pf['title_font'])
        self.room_sensor.grid(row=0)
        tk.Label(self.SensorFrm,text=temper_lst[lang], bg=sense_bg, fg=tempLblCol, font=pf['label_font']).grid(row=1, sticky=tk.W)
        #-temper frame
        temperFrm=tk.Frame(self.SensorFrm,bg=sense_bg)
        tk.Label(temperFrm, text=" ", fg=temperCol,  bg=sense_bg, font=pf['temper_font']).pack(side=tk.LEFT)
        self.room_temper=tk.Label(temperFrm, text="--.-", fg=temperCol,  bg=sense_bg, font=pf['temper_font'])
        self.room_temper.pack(side=tk.LEFT)
        tk.Label(temperFrm, text="°C", fg=temperCol,  bg=sense_bg, font=pf['unit_font']).pack(side=tk.TOP)
        temperFrm.grid(row=2, sticky=tk.E)
        if (self.sense_id==1) or (self.sense_id==2):
            #-Humidity
            tk.Label(self.SensorFrm,text=humidity_lst[lang], bg=sense_bg, fg=tempLblCol, font=pf['label_font']).grid(row=3, sticky=tk.W)
            self.room_humid=tk.Label(self.SensorFrm,text="--%", bg=sense_bg, fg=humidCol, font=pf['humid_font'])
            self.room_humid.grid(row=4, sticky=tk.E)
        elif self.sense_id==3:
            tk.Label(self.SensorFrm,text=pressure_lst[lang], bg=sense_bg, fg=tempLblCol, font=pf['label_font']).grid(row=3, sticky=tk.W)
            self.room_press=tk.Label(self.SensorFrm,text="----.- hPa", bg=sense_bg, fg=pressCol, font=pf['pressure_font'])
            self.room_press.grid(row=4, sticky=tk.E)
            tk.Label(self.SensorFrm,text=altitude_lst[lang], bg=sense_bg, fg=tempLblCol, font=pf['label_font']).grid(row=5, sticky=tk.W)
            self.room_altit=tk.Label(self.SensorFrm,text="- m", bg=sense_bg, fg=altitCol, font=pf['altitude_font'])
            self.room_altit.grid(row=6, sticky=tk.E)            
        #--close panel SensorFrm
        self.SensorFrm.pack(side=tk.LEFT, padx=self.pnlPad, pady=self.pnlPad, fill=tk.BOTH, expand=tk.YES) 
        

     def sensePanel_nextShow(self,show_id=None):
        #cycle: enabled sensors (options SENSEx_EN) then the cpu/ip panel (id 0)
        #show_id: build that panel again (if still enabled) instead of the next one
        global sense_need_update
        order=[sid for sid,en in ((1,opt.SENSE1_EN),(2,opt.SENSE2_EN),(3,opt.SENSE3_EN)) if en]+[0]
        if show_id in order:
            new_id=show_id
        elif self.sense_id in order:
            new_id=order[(order.index(self.sense_id)+1) % len(order)]
        else:
            new_id=order[0]  #first show (sense_id -1)
        if new_id==self.sense_id and show_id is None:
            return  #no sensor enabled, keep the cpu/ip panel
        if self.IPInfoFrm != None:
            self.IPInfoFrm.destroy()
            self.IPInfoFrm=None
        if self.SensorFrm != None:
            self.SensorFrm.destroy()
            self.SensorFrm=None
        self.sense_id=new_id
        if new_id==0:
            self.ipInfo_panel(self.pnlSenseInfo)
            bind_tree(self.IPInfoFrm,'<Button-1>',self.sensePanel_dblClick)
        else:
            self.senseInfo_panel(self.pnlSenseInfo)
            bind_tree(self.SensorFrm,'<Button-1>',self.sensePanel_dblClick)
            sense_need_update=True
        self.paint_selected()


     def sensePanel_visible(self,visible):        
        if not visible:
            if self.IPInfoFrm != None:
                self.IPInfoFrm.destroy()
                self.IPInfoFrm=None
            if self.SensorFrm !=None:
                self.SensorFrm.destroy()
                self.SensorFrm=None
            self.pnlSenseInfo.pack_forget()
        if visible:
            prev_id=self.sense_id  #back from the forecast: the panel shown before it
            self.sense_id=-1
            self.sensePanel_nextShow(prev_id)            
            self.weatherFrm.pack_forget()
            self.pnlSenseInfo.pack(side=tk.LEFT, fill=tk.BOTH, expand=tk.YES, anchor=tk.W)                        
            self.weatherFrm.pack(side=tk.LEFT, fill=tk.BOTH, expand=tk.YES, anchor=tk.W)
            bind_tree(self.pnlSenseInfo,'<Button-1>',self.sensePanel_dblClick)


     def cpuinfo_active(self):
        if self.IPInfoFrm != None:
            return True
        else:
            return False
        
     def senseinfo_active(self):
        if self.SensorFrm != None:
            return True
        else:
            return False    

     #-----------------------------------------------------------------------------
     #----------------------------------------------------------------------------- 
     def weather_panel(self,parent):                
        pf = prof.panel('weather')
        wthr_bg = pf['bg']        
        temperCol=pf['temper_fg']  
        humidCol=pf['humid_fg']
        infoCol=pf['value_fg']
        lblCol=pf['label_fg'] 
        self.img = tk.PhotoImage(file=os.path.join(BASE_DIR,'icons','13.png'))        
        self.wthrFrm=tk.Frame(parent,bg=wthr_bg)
        for row in range(7): # 7 rows
            self.wthrFrm.rowconfigure(row, weight=1) #resize grid height
        self.wthrFrm.rowconfigure(2, weight=0) #place row: no extra height, stays under the temperature
        for row in range(3,7): #feels like, humidity, pressure, wind: same height
            self.wthrFrm.rowconfigure(row, weight=1, uniform='wthr_info')

        self.wthr_descript=tk.Label(self.wthrFrm, text="Clear Sky", fg=pf['descript_fg'], bg=wthr_bg, font=pf['descript_font'], anchor=tk.W)
        self.wthr_descript.grid(row=0, columnspan=4, sticky=tk.W)
        
        temperFrm=tk.Frame(self.wthrFrm,bg=wthr_bg)
        self.wthr_temper=tk.Label(temperFrm, text="24", fg=temperCol,  bg=wthr_bg, font=pf['temper_font'], pady=0)
        self.wthr_temper.pack(side=tk.LEFT)
        tk.Label(temperFrm, text="°C", fg=temperCol,  bg=wthr_bg, font=pf['unit_font']).pack(side=tk.TOP)
        temperFrm.grid(row=1, columnspan=2, sticky=tk.SW)  #bottom of its row, close to the place
        self.wthr_place=tk.Label(self.wthrFrm, text="", fg=pf['place_fg'], bg=wthr_bg, font=pf['place_font'], anchor=tk.W, pady=0)
        self.wthr_place.grid(row=2, columnspan=2, sticky=tk.NW)  #top of its row, close to the temperature
        self.wthr_place_show()

        self.wthr_image=tk.Label(self.wthrFrm, image=self.img,  bg=wthr_bg, anchor=tk.W)
        self.wthr_image.grid(row=1, column=2,  columnspan=2, rowspan=4, sticky=tk.W)  #rows 1-4 (cols 2-3 free there), the icon needs no extra row height

        #(label, texts per language), changed by options_changed()
        self.wthr_lang_lbls=[]
        for row,txt_lst in ((3,feel_lst),(4,humidity_lst),(5,pressure_lst),(6,wind_lst)):
            lbl=tk.Label(self.wthrFrm, text=txt_lst[lang], bg=wthr_bg, fg=lblCol, font=pf['label_font'])
            lbl.grid(row=row, sticky=tk.W)
            self.wthr_lang_lbls.append((lbl,txt_lst))

        self.wthr_like=tk.Label(self.wthrFrm, text="23°C",  fg=infoCol, bg=wthr_bg, font=pf['value_font'])
        self.wthr_like.grid(row=3, column=1, sticky=tk.W)
        self.wthr_humid=tk.Label(self.wthrFrm, text="36%",  bg=wthr_bg, fg=humidCol, font=pf['humid_font'])
        self.wthr_humid.grid(row=4, column=1, sticky=tk.W)
        self.wthr_press=tk.Label(self.wthrFrm, text="1024 hPa",  bg=wthr_bg, fg=infoCol, font=pf['value_font'])
        self.wthr_press.grid(row=5, column=1,  columnspan=2, sticky=tk.W)
        self.wthr_wind=tk.Label(self.wthrFrm, text="2.7 m/s",  bg=wthr_bg, fg=infoCol, font=pf['value_font'])
        self.wthr_wind.grid(row=6, column=1,  sticky=tk.W)
        self.wthr_windDir=tk.Label(self.wthrFrm, text="NA",  bg=wthr_bg, fg=infoCol, font=pf['value_font'])
        self.wthr_windDir.grid(row=6, column=2,  sticky=tk.W)        

        self.wthr_count=tk.Label(self.wthrFrm, text="4",  bg=wthr_bg, fg=lblCol, font=pf['count_font'])
        self.wthr_count.grid(row=6, column=3,  sticky=tk.E) 
        self.wthr_id=tk.Label(self.wthrFrm, text="800",  bg=wthr_bg, fg=lblCol, font=pf['id_font'])
        self.wthr_id.grid(row=5, column=3,  sticky=tk.E)

        self.wthrFrm.pack(side=tk.LEFT, padx=self.pnlPad, pady=self.pnlPad, fill=tk.BOTH, expand=tk.YES)


     def forecast_print(self,parent,prnt_bg,info,day):
        pf = prof.panel('forecast')
        temperCol=pf['temper_fg']
        humidCol=pf['humid_fg']
        windCol=pf['wind_fg']
        pressCol=pf['pressure_fg']
        lblCol=pf['label_fg']
        lblFont=pf['label_font']
        #for x in range(6):
        #    info_rng=forecast_find_day(info,x)
        #    print(info_rng)
        info_rng=forecast_find_day(info,day)
        print(info_rng)
        nslots=info_rng[1]-info_rng[0] # 8 normally, 9 on DST-end day
        self.smlimg=[None]*nslots
        for row in range(7): # 7 rows
            parent.rowconfigure(row, weight=1) #resize grid height
        for col in range(nslots+1): # label column + one per slot
            parent.columnconfigure(col, weight=1) #resize grid height            
        infodate=info['List'][info_rng[0]]['Date']
        #get epoch time
        datepart=infodate.split('-')
        epoch_time= repo.get_epoch(int(datepart[0]),int(datepart[1]),int(datepart[2]),0,0)
        date=tm.localtime(epoch_time)
        wday=date.tm_wday
        daytxt=get_weekDay(wday)+tm.strftime(' %d-%m-%Y',date)
        rel_day=(dt.date(date.tm_year,date.tm_mon,date.tm_mday)-dt.date.today()).days
        if rel_day==0:
            daytxt= today_lst[lang]+' '+daytxt
        elif rel_day==1:
            daytxt= tomorrow_lst[lang]+' '+daytxt
        else:
            daytxt='(+'+str(rel_day)+') '+daytxt
        tk.Label(parent, text=daytxt, bg=prnt_bg, fg=pf['title_fg'], font=pf['title_font']).grid(row=0, columnspan=nslots+1)
        tk.Label(parent, text='Hr',     bg=prnt_bg, fg=lblCol, font=lblFont).grid(row=1, sticky=tk.W)
        #tk.Label(parent, text='Icon',     bg=prnt_bg, fg=lblCol, font=lblFont).grid(row=2, sticky=tk.W)
        tk.Label(parent, text='°C',   bg=prnt_bg, fg=lblCol, font=lblFont).grid(row=3, sticky=tk.W)
        tk.Label(parent, text='%', bg=prnt_bg, fg=lblCol, font=lblFont).grid(row=4, sticky=tk.W)
        tk.Label(parent, text='hPa', bg=prnt_bg, fg=lblCol, font=lblFont).grid(row=5, sticky=tk.W)
        tk.Label(parent, text='m/s',     bg=prnt_bg, fg=lblCol, font=lblFont).grid(row=6, sticky=tk.W)
        for idx in range(info_rng[0],info_rng[1]):
            col=idx-info_rng[0]
            hour = info['List'][idx]['Hour']+':'
            tk.Label(parent, text=hour,  bg=prnt_bg, fg=lblCol, font=lblFont).grid(row=1, column=col+1)
            icon_num=icon_map_day.get(info['List'][idx]['Id'],ICON_UNKNOWN)
            if (hour>='20:') or (hour<='06:'):
                if icon_num in icon_night_map.keys():
                    icon_num=icon_night_map[icon_num]
            icon_file=os.path.join(BASE_DIR,'small_icons',str(icon_num)+'.png')
            self.smlimg[col] = tk.PhotoImage(file=icon_file)
            imgLbl=tk.Label(parent, image=self.smlimg[col],  bg=prnt_bg)
            imgLbl.grid(row=2, column=col+1)
            if idx==info_rng[0]:
                self.frcstBack=imgLbl
            if idx==info_rng[1]-1:
                self.frcstForw=imgLbl    
            temper='{:.1f}'.format(info['List'][idx]['Temper'])
            tk.Label(parent, text=temper,  bg=prnt_bg, fg=temperCol, font=pf['temper_font']).grid(row=3, column=col+1, sticky=tk.W)
            humid='{}'.format(info['List'][idx]['Humidity'])
            tk.Label(parent, text=humid,  bg=prnt_bg, fg=humidCol, font=pf['humid_font']).grid(row=4, column=col+1, sticky=tk.W)
            press='{}'.format(info['List'][idx]['Pressure'])
            tk.Label(parent, text=press,  bg=prnt_bg, fg=pressCol, font=pf['pressure_font']).grid(row=5, column=col+1, sticky=tk.W)
            wind='{:.1f}'.format(info['List'][idx]['Wind'])
            windDeg=get_windDir(info['List'][idx]['WindDeg'])
            tk.Label(parent, text=wind+windDeg, bg=prnt_bg, fg=windCol, font=pf['wind_font']).grid(row=6, column=col+1, sticky=tk.W)


     def forcast_next_event(self,forw):
        print('Next '+str(forw))
        if forw:
            self.frcst_day += 1
            last_day=len(forecast_days(self.frcst_info))-1
            if self.frcst_day > last_day:
                self.frcst_day=last_day
        else:
            self.frcst_day -= 1
            if self.frcst_day < 0:
                self.frcst_day=0            
        self.forcstFrm.destroy()
        self.forecast_panel(self.weatherFrm,self.frcst_info)


     #bind back-force image ivents
     def bind_next(self):
        if self.frcstBack is self.frcstForw:
            #one slot, one icon for both: back on the last day, else forward
            last_day=len(forecast_days(self.frcst_info))-1
            forw = self.frcst_day < last_day
            self.frcstBack.bind('<Button-1>', lambda e: self.forcast_next_event(forw))
            return
        self.frcstBack.bind('<Button-1>', lambda e, forw=False : self.forcast_next_event(forw))
        self.frcstForw.bind('<Button-1>', lambda e, forw=True : self.forcast_next_event(forw))


     def forecast_panel(self,parent,info):
        wthr_bg = prof.panel('forecast')['bg']
        self.forcstFrm=tk.Frame(parent,bg=wthr_bg)        
        self.forecast_print(self.forcstFrm,wthr_bg,info,self.frcst_day)
        self.forcstFrm.pack(side=tk.LEFT, padx=self.pnlPad, pady=self.pnlPad, fill=tk.BOTH, expand=tk.YES)
        bind_tree(self.forcstFrm,'<Button-1>',self.weatherPanel_dblClick)        
        self.bind_next()
        self.paint_selected()
        if self.frcst_tmout != None:
            self.root.after_cancel(self.frcst_tmout)        
        self.frcst_tmout=self.root.after(FORECAST_TIME*1000,self.weatherPanel_change)


     def weatherPanel_change(self):
        if self.wthrFrm_on:
           if self.frcst_loading:
               return
           print('get forcast info')
           self.frcst_loading=True
           #fetch in a thread so the GUI (clock) does not freeze
           thrd.Thread(target=self.__fetch_forecast, daemon=True).start()
        else:
           if self.frcst_tmout != None:
               self.root.after_cancel(self.frcst_tmout)
           self.frcst_tmout=None    
           self.forcstFrm.destroy()
           self.forcstFrm=None           
           self.sensePanel_visible(True)
           self.wthrFrm.pack(side=tk.LEFT, padx=self.pnlPad, pady=self.pnlPad, fill=tk.BOTH, expand=tk.YES)
           self.wthrFrm_on=True
     
     def __fetch_forecast(self):
        try:
            info = wthr.get_forecast_info()
        except Exception as e:
            info = {'Error':str(e)}
        self.post(self.__show_forecast,info)

     def __show_forecast(self,info):
        self.frcst_loading=False
        if info['Error'] != '' or not info['List'] or not self.wthrFrm_on:
            return
        self.frcst_info = info
        self.sensePanel_visible(False)
        self.wthrFrm.pack_forget()
        self.wthrFrm_on=False
        if self.selected=='sense':
            self.select_panel('weather')  #the forecast hides the sense panel
        #show today, or tomorrow after 20:00
        show_date = dt.date.today()
        if tm.localtime(tm.time()).tm_hour >= 20:
            show_date += dt.timedelta(days=1)
        days = forecast_days(info)
        show_date = show_date.strftime('%Y-%m-%d')
        self.frcst_day = days.index(show_date) if show_date in days else 0
        self.forecast_panel(self.weatherFrm,self.frcst_info)

     #-----------------------------------------------------------------------------
     #-----------------------------------------------------------------------------
     def init_clock_window(self):
        self.pnlPad=3  #default panel padx, pady
        #----------------------
        #  panel buttons left
        #----------------------
        btn_col = "sky blue"
        self.pnlButton =  tk.Frame(self.root, bg=btn_col, width=20, padx=1)
        self.keys_panel(self.pnlButton)
        self.pnlButton.pack(side=tk.LEFT, fill=tk.Y)
        self.pnlButton.pack_propagate(False) #enable Frame width=20
        #self.pnlButton.bind('<Enter>',self.buttonPanel_enter)
        bind_tree(self.pnlButton,'<Enter>',self.buttonPanel_enter)
        #self.pnlButton.bind('<Leave>',self.buttonPanel_leave)
        bind_tree(self.pnlButton,'<Leave>',self.buttonPanel_leave)
        self.buttonPanel_leave(None)

        #----------------
        #  panel right
        #----------------
        self.pnlClock =  tk.Frame(self.root, bg=prof.panel('clock')['border'], relief=tk.GROOVE, borderwidth=2)
        self.clock_panel(self.pnlClock)
        self.pnlClock.pack(side=tk.TOP, fill=tk.X)
        bind_tree(self.pnlClock,'<Button-1>',self.clockPanel_dblClick)

        #----------------
        # panel bottom 
        #----------------
        pnlBottom = tk.Frame(self.root)
        #--panel Senseinfo
        self.pnlSenseInfo = tk.Frame(pnlBottom, bg=prof.panel('sensor')['border'], relief=tk.GROOVE, borderwidth=2)
        self.sensePanel_nextShow()
        self.pnlSenseInfo.pack(side=tk.LEFT, fill=tk.BOTH, expand=tk.YES, anchor=tk.W)
        bind_tree(self.pnlSenseInfo,'<Button-1>',self.sensePanel_dblClick)

        #--panel Weather
        self.weatherFrm = tk.Frame(pnlBottom, bg=prof.panel('weather')['border'], relief=tk.GROOVE, borderwidth=2)
        self.weather_panel(self.weatherFrm)
        self.weatherFrm.pack(side=tk.LEFT, fill=tk.BOTH, expand=tk.YES, anchor=tk.W)
        bind_tree(self.weatherFrm,'<Button-1>',self.weatherPanel_dblClick)
        #--close panel Bottom  
        pnlBottom.pack(side=tk.BOTTOM, fill=tk.BOTH, expand=tk.YES)

        
#======== Time Thread ========
def update_guiDateTime(clk: Gui):
     if exit:
          return
     try:
          time_inf = tm.localtime(tm.time())
          #print(time_inf)
          time = "{0:02d}:{1:02d}:{2:02d}".format(time_inf.tm_hour,time_inf.tm_min,time_inf.tm_sec)
          clk.update_clock(time)
          date = "{0:d}/{1:d}/{2:d}/{3:d}".format(time_inf.tm_mday,time_inf.tm_mon,time_inf.tm_year,time_inf.tm_wday)
          clk.update_date(date)
     except (RuntimeError, tk.TclError):
          pass

def time_thread():
     global gui,exit
     while True:
          tm.sleep(1)
          if exit:
               break
          gui.post(update_guiDateTime,gui)


#======== Weather Thread ======
def set_wthr_pressure(info):
     global wthr_pressure
     #keep last good value, a failed request leaves Pressure at 0
     press = info['Pressure']
     if info['Error']=='' and isinstance(press,(int,float)) and press>0:
          wthr_pressure = info['Pressure']

def weather_thread(tmout):
     global gui,exit,wthr_count,wthr_pressure,wthr_refresh
     tm_cnt=0
     wthr_count=1
     try:
          info = wthr.get_weather_info()
          set_wthr_pressure(info)
          if not exit:
               gui.post(gui.update_weather,info)
     except (RuntimeError, tk.TclError):
          return
     except Exception:
          pass
     while True:          
          if exit:
               break
          tm_cnt += 1
          if tm_cnt>tmout or wthr_refresh:
            wthr_refresh=False
            wthr_count += 1
            try:
                info = wthr.get_weather_info()
                set_wthr_pressure(info)
                if exit:
                   break
                gui.post(gui.update_weather,info)
            except (RuntimeError, tk.TclError):
                break
            except Exception:
                pass            
            tm_cnt=0
          tm.sleep(1)


#======== Sensor Thread ======
# only read for display, sensor_server saves records to the repository
sensor_info = {'sens1': {}, 'sens2': {}, 'sens3': {}, 'sens4': {}}

def update_seaPressure(info):
    global wthr_pressure
    seaPress = info['SeaPressure']
    if seaPress != wthr_pressure:
        if USE_PI_SENSE_HAT:
            sense4.set_sea_pressure(wthr_pressure)
        else:    
            sense3.set_sea_pressure(wthr_pressure)
        print('Update mpl1315 sea pressure : %d' %wthr_pressure)

# read only the enabled sensors (options SENSEx_EN)
def read_sensors_info():
    print('*read_sensors_info*')
    opt.reload_if_changed()  # options.json may be changed by an other program
    if USE_PI_SENSE_HAT:
        if opt.SENSE1_EN or opt.SENSE3_EN:
            sensor_info['sens4'] = sense4.get_sensor_info()
    else:
        if opt.SENSE1_EN:
            sensor_info['sens1'] = sense1.get_sensor_info()
        if opt.SENSE3_EN:
            sensor_info['sens3'] = sense3.get_sensor_info()
    if opt.SENSE2_EN:
        sensor_info['sens2'] = sense2.get_sensor_info()
    if opt.SENSE3_EN:
        update_seaPressure(sensor_info['sens4'] if USE_PI_SENSE_HAT else sensor_info['sens3'])

def get_sensors_info():
    global gui
    if gui.sense_id==1:
        if USE_PI_SENSE_HAT:
            return sensor_info['sens4']
        else:
            return sensor_info['sens1']
    elif gui.sense_id==2:
        return sensor_info['sens2']
    elif gui.sense_id==3:
        if USE_PI_SENSE_HAT:
            return sensor_info['sens4']
        else:
            return sensor_info['sens3']
    else:
        return sensor_info['sens1']

#run in Tk thread, sense_id may change while reading
def update_sensor_gui():
    if gui.senseinfo_active():
        gui.update_sensor(get_sensors_info())

def sensor_thread(tmout):
    global gui,exit,sense_need_update
    sense_tm_cnt=0
    try:
        read_sensors_info()
        if exit:
            return
        gui.post(update_sensor_gui)
    except (RuntimeError, tk.TclError):
        return
    except Exception:
        pass
    while True:          
        if exit:
            break
        sense_tm_cnt += 1        
        if sense_tm_cnt>tmout:
            try:
                read_sensors_info()
                if exit:
                   break             
                gui.post(update_sensor_gui)
            except (RuntimeError, tk.TclError):
                break
            except Exception:
                pass
            sense_tm_cnt=0
        if sense_need_update:
            try:
                gui.post(update_sensor_gui)
            except (RuntimeError, tk.TclError):
                break
            except Exception:
                pass
            sense_need_update=False
        tm.sleep(1)


#======== lanIp Thread ========          
def cpuInfo_thread():
     global gui,exit
     battery = batt.INA219()
     while True:          
          if exit:
               break
          try:
              if not gui.cpuinfo_active():
                  tm.sleep(1)
                  continue
              #print('get cpu info...')
              cpu_usage=cpu.get_cpuUsage()
              if exit:
                   break
              cpu_temp=cpu.get_cpuTemp()
              if exit:
                   break          
              gui.post(gui.update_cpu,cpu_usage,cpu_temp)
              gui.post(gui.update_ethIp,ip.get_ip_address("eth0"))
              if exit:
                   break 
              gui.post(gui.update_wanIp,ip.get_ip_address("wlan0"))
              gui.post(gui.update_wifiName,ip.get_wifi_name())
              if exit:
                   break
              if battery.exist():
                   bat_info=batt.get_baterry_info(battery)
                   if exit:         
                       break
                   gui.post(gui.update_battery,bat_info['Percent'],bat_info['Current'])
              else:
                   gui.post(gui.update_battery,0,0)
          except (RuntimeError, tk.TclError):
              break
          except Exception:
              pass    
          if exit:
               break          
          tm.sleep(5)

#======== cansel thread sleep  ========
def cansel_threads():
    pass

#======== register display keys =======
def register_keys():
    try:
        from gpiozero import Button
        global key1,key2,key3
        key1 = Button(18)
        key2 = Button(23)
        key3 = Button(24)
        key1.when_released = gui.key1_press
        key2.when_released = gui.key2_press
        key3.when_released = gui.key3_press
    except:
        print('Fail register Keys')
        return        


#======== Sreen Saver ========
def screensaver_disable(disable):
    try:        
        if disable:
            proc.run(["xset", "-dpms"])
            proc.run(["xset", "s","off"])
        else:
            proc.run(["xset", "+dpms"])
            proc.run(["xset", "s","on"])
    except:  
        return        

               
#======== Main =============== 
screensaver_disable(True)
gui = Gui()
# register Keys
register_keys()
# start time thread
tm_thrd=thrd.Thread(target=time_thread, daemon=True)
tm_thrd.start()
# start lanIp thread
cpu_thrd=thrd.Thread(target=cpuInfo_thread, daemon=True)
cpu_thrd.start()
# start wheather thread
wether_thrd=thrd.Thread(target=weather_thread, args=(120,), daemon=True) # sec update
wether_thrd.start()
# start sensor thread
sensor_thrd=thrd.Thread(target=sensor_thread, args=(60,), daemon=True) # sec update
sensor_thrd.start()
# no sensor_server daemon on Windows, run it in a thread to update the repository
srv_thrd=None
if sys.platform.startswith('win'):
    import sensor_server as srv
    srv_thrd=thrd.Thread(target=srv.run, args=(srv.SENSOR_PERIOD,srv.WEATHER_PERIOD), daemon=True)
    srv_thrd.start()

try:
    gui.run()
except KeyboardInterrupt:
    pass
finally:
    exit = True
    try:
        gui.root.destroy()
    except Exception:
        pass
    cansel_threads()
    tm_thrd.join(timeout=1)
    cpu_thrd.join(timeout=1)
    wether_thrd.join(timeout=1)
    sensor_thrd.join(timeout=1)
    if srv_thrd:
        srv.stop_event.set()
        srv_thrd.join(timeout=2)

screensaver_disable(False)
print("End...")
