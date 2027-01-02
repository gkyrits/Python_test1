import tkinter as tk
import time as tm
import repository as repo
import options as opt

LCD_SIZE = opt.LCD_SIZE
FULL_SCREEN = opt.FULL_SCREEN

CURRENT_PLOT = 1
IDLE_TIME = 30  # sec without a touch or key after the graph is drawn, then it closes (like Back)
REDRAW_WAIT = 5  # sec after the last change of the selections, then the graph is drawn again
backhours = 48
win_col = "light yellow"
canvas_col = "snow2"
win_font=('Arial', 7)
win_fontB=('Arial', 7, 'bold')
but_font=('Arial', 8, 'bold')

canvas_inf_space = 14

time_data = []
web_temp_data = []
web_humid_data = []
sens_press_data = []
sens_temp_data = []
sens_humid_data = []
last_vals = {}  #per plot: (value used, value as read) of the last reading, see filter_jump()

web_temp_rng = [0,0]
web_humid_rng = [0,0]
sens_press_rng = [0,0]
sens_temp_rng = [0,0]
sens_humid_rng = [0,0]

web_temp_col = 'red'
web_humid_col = 'blue'
sens_press_col = 'green'
sens_temp_col = 'magenta'
sens_humid_col = 'steel blue'

web_temp_val   = True
web_humid_val  = False
sens_press_val = False
sens_temp_val  = False
sens_humid_val = False 

pltpadx=3
replot_needed = False
backhours_changed = False
backepoch = 0

infofrm = None
valuefrm = None        #box with the values at the red time line
sel_col = 'orange'     #control selected with the keyboard
key_ctrls = []         #controls in keyboard order, the canvas first
key_idx = None         #selected one, None: no key pressed yet
key_saved_bg = None
cursor_x = None        #x of the red time line
idle_timer = None
draw_timer = None      #the next drawing, see request_draw()
drawing = False
draw_again = False     #stop this drawing and start again
drawn_size = None
form_win = None
backhours_lbl = None

############################################################

def clear_data():
    global time_data,web_temp_data,web_humid_data
    time_data.clear()    
    web_temp_data.clear()
    web_humid_data.clear()
    sens_press_data.clear()
    sens_temp_data.clear()
    sens_humid_data.clear()
    last_vals.clear()


#replace a single wrong reading (more than limit away from the previous one) with the previous value
#the second reading in a row near the new level is accepted, so a lasting change is drawn
def filter_jump(name,val,limit):
    if val is None:
        return None
    used, raw = last_vals.get(name, (val, val))
    if abs(val - used) <= limit or abs(val - raw) <= limit:
        used = val
    last_vals[name] = (used, val)
    return used


def parce_info(year,month,backepoch,info):
    recordepoch = info.get('epoch')  #records of an earlier month file carry their own epoch
    if recordepoch is None:
        recordepoch = repo.get_epoch(year, month, int(info['day']), int(info['time'].split(':')[0]), int(info['time'].split(':')[1]))
    sens1 = info['info']['sens1']
    sens2 = info['info']['sens2']
    sens3 = info['info']['sens3']
    web = info['info']['web']
    rec_time = (recordepoch - backepoch)/60 #in minutes    
    rec_web_temp = web['Temperature']
    rec_web_humid = web['Humidity']
    rec_sens_press = sens3['Pressure']
    rec_sens_temp = sens1['Temperature']
    rec_sens_humid = sens1['Humidity']
    #all zeros is no reading (sensor disabled or failed): None, filled in fill_missing()
    if rec_sens_temp == 0 and rec_sens_humid == 0:
        rec_sens_temp = rec_sens_humid = None
    if rec_web_temp == 0 and rec_web_humid == 0:  #no weather request succeeded yet
        rec_web_temp = rec_web_humid = None
    if rec_sens_press == 0:
        rec_sens_press = None
    #check if data is in range
    if rec_web_temp is not None:
        if rec_web_temp < -20 or rec_web_temp > 50:
            return
        if rec_web_humid < 0 or rec_web_humid > 100:
            return
    if rec_sens_press is not None:
        if rec_sens_press < 900 or rec_sens_press > 1100:
            return
    #a single jump is replaced by the previous value
    rec_web_temp = filter_jump('web_temp', rec_web_temp, 10)
    rec_web_humid = filter_jump('web_humid', rec_web_humid, 10)
    rec_sens_press = filter_jump('sens_press', rec_sens_press, 5)
    rec_sens_temp = filter_jump('sens_temp', rec_sens_temp, 5)
    rec_sens_humid = filter_jump('sens_humid', rec_sens_humid, 5)
    #not add if there is no reading at all
    if rec_web_temp is None and rec_sens_press is None and rec_sens_temp is None:
        return
    #add data to lists
    time_data.append(rec_time)
    web_temp_data.append(rec_web_temp)
    web_humid_data.append(rec_web_humid)
    sens_press_data.append(rec_sens_press)
    sens_temp_data.append(rec_sens_temp)
    sens_humid_data.append(rec_sens_humid)


#replace None (no reading) with the previous value, the leading ones with the first reading (0 if none)
def fill_missing(data):
    last = next((val for val in data if val is not None), 0)
    for i, val in enumerate(data):
        if val is None:
            data[i] = last
        else:
            last = val


def get_initdata():
    global backepoch
    print('---read data file---')
    year = tm.localtime().tm_year
    if CURRENT_PLOT==1:
        month = tm.localtime().tm_mon
        day = tm.localtime().tm_mday
        hour = tm.localtime().tm_hour
        mint = tm.localtime().tm_min
    else:
        month = 1
        day=31
        hour=23
        mint=59
    startepoch = repo.get_epoch(year, month, day, hour, mint)
    backepoch = startepoch - backhours * 3600
    info_list = repo.load_info_binary(year, month, day, hour, mint, backhours)
    clear_data()
    if info_list:
        for info in info_list:
            parce_info(year,month,backepoch,info)
    for data in (web_temp_data, web_humid_data, sens_press_data, sens_temp_data, sens_humid_data):
        fill_missing(data)
    if len(time_data)>0 :
        web_temp_rng[0] = min(web_temp_data)
        web_temp_rng[1] = max(web_temp_data)
        web_humid_rng[0] = min(web_humid_data)
        web_humid_rng[1] = max(web_humid_data)
        sens_press_rng[0] = min(sens_press_data)
        sens_press_rng[1] = max(sens_press_data)
        sens_temp_rng[0] = min(sens_temp_data)
        sens_temp_rng[1] = max(sens_temp_data)
        sens_humid_rng[0] = min(sens_humid_data)
        sens_humid_rng[1] = max(sens_humid_data)
    print('w  temp  min:%.1f max:%.1f' % ( web_temp_rng[0],  web_temp_rng[1]))    
    print('s1 temp  min:%.1f max:%.1f' % ( sens_temp_rng[0],  sens_temp_rng[1]))
    print('w  humid min:%.1f max:%.1f' % ( web_humid_rng[0],  web_humid_rng[1])) 
    print('s1 humid min:%.1f max:%.1f' % ( sens_humid_rng[0],  sens_humid_rng[1]))
    print('s3 press min:%.1f max:%.1f' % ( sens_press_rng[0],  sens_press_rng[1]))

#################################################################

def plotCbx_change():
    global replot_needed
    replot_needed = True
    selection_changed()

#more changes can follow, draw when there is none for REDRAW_WAIT
def selection_changed():
    request_draw(REDRAW_WAIT)
    idle_restart()


def form_open():
    try:
        return form_win is not None and bool(form_win.winfo_exists())
    except tk.TclError:  #the application was closed
        return False


#a touch, a key or the end of a drawing: the graph closes IDLE_TIME after the last one
def idle_restart():
    global idle_timer
    idle_stop()
    if not drawing and form_open():
        idle_timer = form_win.after(int(IDLE_TIME*1000), idle_exit)

def idle_stop():
    global idle_timer
    if idle_timer is not None:
        form_win.after_cancel(idle_timer)
        idle_timer = None

def idle_exit():
    global idle_timer
    idle_timer = None
    if form_open():
        btn_exit(form_win)


#draw after sec, instead of an earlier request
def request_draw(sec):
    global draw_timer
    draw_stop()
    draw_timer = form_win.after(int(sec*1000), start_draw)

def draw_stop():
    global draw_timer
    if draw_timer is not None:
        form_win.after_cancel(draw_timer)
        draw_timer = None

#every drawing starts here, from the timer: read the data if the hours changed and draw
def start_draw():
    global draw_timer,drawing,draw_again,replot_needed,backhours_changed
    draw_timer = None
    if not form_open():
        return
    if drawing:  #called from an update() of the running drawing
        draw_again = True
        return
    if not canvas.winfo_viewable():  #wait for the window, to show the graph while drawing
        request_draw(0.05)
        return
    drawing = True
    draw_again = False
    idle_stop()
    try:
        read_data = backhours_changed
        replot_needed = backhours_changed = False  #a change while drawing sets them again
        if read_data:
            waitWin = opt.wait_msg('Please wait...')
            try:
                get_initdata()
            finally:
                waitWin.destroy()
        if form_open():
            draw_plots(canvas)
    finally:
        drawing = False
        if form_open():
            if draw_again:
                request_draw(0)
            else:
                idle_restart()

#show what is drawn, False: stop drawing (window closed or a new drawing is needed)
def draw_update(canvas):
    try:
        canvas.update()
        return bool(canvas.winfo_exists()) and not draw_again
    except tk.TclError:
        return False


def btn_exit(win):
    global web_temp_val,web_humid_val,sens_press_val,sens_temp_val,sens_humid_val
    idle_stop()
    draw_stop()
    web_temp_val = web_temp_var.get()
    web_humid_val = web_humid_var.get()
    sens_press_val = sens_press_var.get()
    sens_temp_val = sens_temp_var.get()
    sens_humid_val = sens_humid_var.get()    
    win.destroy() 


def find_screen_pos(min_val, max_val, val, min_pos, max_pos):
    val_mxmn = max_val - min_val
    pos_mxmn = max_pos - min_pos
    k = pos_mxmn / val_mxmn
    d1 = val - min_val
    fd2 = d1 * k
    fvalue = min_pos + fd2
    value = round(fvalue)
    return value


def draw_plot_time_info(canvas):
    global backepoch
    ypos=8; xpos=5
    width = canvas.winfo_width()
    height = canvas.winfo_height()
    #draw time info
    if len(time_data)==0 :
        return
    starttime=tm.strftime('%d/ %H:%M',tm.localtime(backepoch+time_data[0]*60))
    endtime=tm.strftime('%d/ %H:%M',tm.localtime(backepoch+time_data[-1]*60))
    dateplot=tm.strftime('%B %Y',tm.localtime(backepoch+time_data[min(1,len(time_data)-1)]*60))      
    canvas.create_text(xpos,height-ypos,text=starttime, font=win_font, anchor=tk.W)
    canvas.create_text(width-xpos,height-ypos,text=endtime, font=win_font, anchor=tk.E)
    xpos=(width-len(dateplot))/2-15
    canvas.create_text(xpos,height-ypos, text=dateplot, fill='blue', font=win_font, anchor=tk.W)    
    #draw time grid lines at 00:00 
    grid_draw=False    
    for i in range(len(time_data)):       
        rec_time = tm.localtime(backepoch+time_data[i]*60)
        x1 = find_screen_pos(0,len(time_data),i,pltpadx,width-pltpadx)
        if (rec_time.tm_min>10):
            grid_draw=False        
        if (rec_time.tm_hour==0) and (rec_time.tm_min<=10) and not grid_draw:
            canvas.create_line(x1,0,x1,height-13,fill='black',dash=(2,2))
            if not draw_update(canvas):
                return
            grid_draw=True
        if backhours <= 48:
            if (rec_time.tm_hour==12) and (rec_time.tm_min<=10) and not grid_draw:
                canvas.create_line(x1,0,x1,height-13,fill='orange',dash=(2,2))
                grid_draw=True  
            

#sel: selections at the start of the drawing
def draw_limits(sel):
    global leftfrm,infofrm
    if infofrm:
        infofrm.destroy()
    infofrm = tk.Frame(leftfrm, bg=win_col)
    rowidx=0
    if sel['web_temp'] :
        tk.Label(infofrm, text='W Temp:', fg='white', bg=web_temp_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1
        tk.Label(infofrm, text='˄ %.1f' % web_temp_rng[1], bg=win_col, fg=web_temp_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1        
        tk.Label(infofrm, text='˅ %.1f' % web_temp_rng[0], bg=win_col, fg=web_temp_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1
    if sel['sens_temp'] :
        tk.Label(infofrm, text='S Temp:', fg='white', bg=sens_temp_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1
        tk.Label(infofrm, text='˄ %.1f' % sens_temp_rng[1], bg=win_col, fg=sens_temp_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1           
        tk.Label(infofrm, text='˅ %.1f' % sens_temp_rng[0], bg=win_col, fg=sens_temp_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1
    if sel['web_humid'] :
        tk.Label(infofrm, text='W Humid:', fg='white', bg=web_humid_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1
        tk.Label(infofrm, text='˄ %.1f' % web_humid_rng[1], bg=win_col, fg=web_humid_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1        
        tk.Label(infofrm, text='˅ %.1f' % web_humid_rng[0], bg=win_col, fg=web_humid_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1
    if sel['sens_humid'] :
        tk.Label(infofrm, text='S Humid:', fg='white', bg=sens_humid_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1
        tk.Label(infofrm, text='˄ %.1f' % sens_humid_rng[1], bg=win_col, fg=sens_humid_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1        
        tk.Label(infofrm, text='˅ %.1f' % sens_humid_rng[0], bg=win_col, fg=sens_humid_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1
    if sel['sens_press'] :
        tk.Label(infofrm, text='S Press:', fg='white', bg=sens_press_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1
        tk.Label(infofrm, text='˄ %.1f' % sens_press_rng[1], bg=win_col, fg=sens_press_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1         
        tk.Label(infofrm, text='˅ %.1f' % sens_press_rng[0], bg=win_col, fg=sens_press_col, font=win_fontB).grid(row=rowidx, sticky=tk.W); rowidx += 1       
    for row in range(rowidx): 
        infofrm.rowconfigure(row, weight=1) #resize grid height         
    infofrm.pack(side=tk.TOP, fill=tk.Y)    


def draw_plots(canvas):
    global drawn_size
    drawn_size = (canvas.winfo_width(), canvas.winfo_height())
    #the check buttons can change while drawing
    sel = {'web_temp': web_temp_var.get(), 'web_humid': web_humid_var.get(), 'sens_press': sens_press_var.get(),
           'sens_temp': sens_temp_var.get(), 'sens_humid': sens_humid_var.get()}
    #get height and width of canvas    
    width = canvas.winfo_width()
    height = canvas.winfo_height()-canvas_inf_space
    #print(width,height)    
    #draw rectangle
    delete_info(None)
    canvas.delete('all')
    canvas.create_rectangle(2,2,width-3,height-3,fill=canvas_col)
    #estimate temper limits
    print('---estimate limits---')
    if sel['web_temp'] and sel['sens_temp']:
        min_temp = min(web_temp_rng[0],sens_temp_rng[0])
        max_temp = max(web_temp_rng[1],sens_temp_rng[1])     
    elif sel['web_temp']:
        min_temp = web_temp_rng[0]
        max_temp = web_temp_rng[1]        
    elif sel['sens_temp']:
        min_temp = sens_temp_rng[0]
        max_temp = sens_temp_rng[1]
    #min/max temp nearly lower 0.5 decade
    if sel['web_temp'] or sel['sens_temp']:
        print(min_temp,max_temp)       
        min_temp = min_temp - (min_temp % 5)    
        max_temp = max_temp + (5 - max_temp % 5)
        print(min_temp,max_temp)  
    #estimate humid limits
    min_df_humd = 30
    max_df_humd = 60
    if sel['web_humid'] and sel['sens_humid']:
        min_humid = min(min_df_humd,web_humid_rng[0],sens_humid_rng[0])
        max_humid = max(max_df_humd,web_humid_rng[1],sens_humid_rng[1])
    elif sel['web_humid']:
        min_humid = min(min_df_humd,web_humid_rng[0])
        max_humid = max(max_df_humd,web_humid_rng[1])
    elif sel['sens_humid']:
        min_humid = min(min_df_humd,sens_humid_rng[0])
        max_humid = max(max_df_humd,sens_humid_rng[1])
    #min/max humid nearly lower 1 decade
    if sel['web_humid'] or sel['sens_humid']:
        print(min_humid,max_humid)
        min_humid = min_humid - (min_humid % 10)
        max_humid = max_humid + (10 - max_humid % 10)
        print(min_humid,max_humid)
    #estimate press limits
    if sel['sens_press'] :
        min_press = sens_press_rng[0]
        max_press = sens_press_rng[1]
        #min/max press nearly lower 1 decade
        print(min_press,max_press)
        min_press = min_press - (min_press % 10)
        max_press = max_press + (10 - max_press % 10)
        print(min_press,max_press)
    max_time = len(time_data)
    update_rec = max_time // 60
    print('plot %d rec start' % max_time)
    #----draw info data----    
    for i in range(max_time-1):
        x1 = find_screen_pos(0,max_time,i,pltpadx,width-pltpadx)
        x2 = find_screen_pos(0,max_time,i+1,pltpadx,width-pltpadx)
        #draw web_temp_data
        if sel['web_temp'] :
            y1 = find_screen_pos(min_temp,max_temp,web_temp_data[i],height-pltpadx,pltpadx)
            y2 = find_screen_pos(min_temp,max_temp,web_temp_data[i+1],height-pltpadx,pltpadx)
            canvas.create_line(x1,y1,x2,y2,fill=web_temp_col)    
        #draw web_humid_data
        if sel['web_humid'] :
            #draw smooth line from 4 points
            if i>1:
                data1=(web_humid_data[i-2]+web_humid_data[i-1]+web_humid_data[i]+web_humid_data[i+1])/4.0
            else:
                data1=web_humid_data[i]
            if i<(max_time-3):
                data2=(web_humid_data[i-1]+web_humid_data[i]+web_humid_data[i+1]+web_humid_data[i+2])/4.0
            else:    
                data2=web_humid_data[i+1]         
            #print(data1,data2)                 
            y1 = find_screen_pos(min_humid,max_humid,data1,height-pltpadx,pltpadx)
            y2 = find_screen_pos(min_humid,max_humid,data2,height-pltpadx,pltpadx)
            canvas.create_line(x1,y1,x2,y2,fill=web_humid_col)
        #draw sens_press_data
        if sel['sens_press'] :
            y1 = find_screen_pos(min_press,max_press,sens_press_data[i],height-pltpadx,pltpadx)
            y2 = find_screen_pos(min_press,max_press,sens_press_data[i+1],height-pltpadx,pltpadx)
            canvas.create_line(x1,y1,x2,y2,fill=sens_press_col)  
        #draw sens_temp_data
        if sel['sens_temp'] :
            y1 = find_screen_pos(min_temp,max_temp,sens_temp_data[i],height-pltpadx,pltpadx)
            y2 = find_screen_pos(min_temp,max_temp,sens_temp_data[i+1],height-pltpadx,pltpadx)
            canvas.create_line(x1,y1,x2,y2,fill=sens_temp_col)
        #draw sens_humid_data
        if sel['sens_humid'] :
            #draw smooth line from 4 points
            if i>1:
                data1=(sens_humid_data[i-2]+sens_humid_data[i-1]+sens_humid_data[i]+sens_humid_data[i+1])/4.0
            else:
                data1=sens_humid_data[i]
            if i<(max_time-3):
                data2=(sens_humid_data[i-1]+sens_humid_data[i]+sens_humid_data[i+1]+sens_humid_data[i+2])/4.0
            else:    
                data2=sens_humid_data[i+1]
            #print(data1,data2)    
            y1 = find_screen_pos(min_humid,max_humid,data1,height-pltpadx,pltpadx)
            y2 = find_screen_pos(min_humid,max_humid,data2,height-pltpadx,pltpadx)
            canvas.create_line(x1,y1,x2,y2,fill=sens_humid_col)
        #update canvas every some points        
        if (update_rec > 0) and (i % update_rec == 0) and (i > 0):
            #print('plot %d rec' % i)
            if not draw_update(canvas):
                return
    print('plot end')
    if not draw_update(canvas):
        return
    draw_plot_time_info(canvas)
    if draw_update(canvas):
        draw_limits(sel)


def canvas_resize(event):
    # Draw the plots when the canvas gets its size or is resized
    if (event.width, event.height) != drawn_size:
        request_draw(0.05)


def delete_info(event):
    global valuefrm
    canvas.delete('clickline')
    canvas.delete('infowin')
    if valuefrm is not None:
        valuefrm.destroy()
        valuefrm = None


def print_info(timeidx,infowin):    
    value = []
    value_col= []
    if web_temp_var.get() :
        value.append('w temp: {}°C'.format(web_temp_data[timeidx]))
        value_col.append(web_temp_col)   
    if sens_temp_var.get() :
        value.append('s temp: {}°C'.format(sens_temp_data[timeidx]))
        value_col.append(sens_temp_col)         
    if web_humid_var.get() :
        value.append('w humid: {}%'.format(web_humid_data[timeidx]))
        value_col.append(web_humid_col)
    if sens_humid_var.get() :
        value.append('s humid: {}%'.format(sens_humid_data[timeidx]))
        value_col.append(sens_humid_col)        
    if sens_press_var.get() :
        value.append('press: {}hPa'.format(sens_press_data[timeidx]))
        value_col.append(sens_press_col)
    #print values
    rows=len(value)
    clicktime=tm.strftime('%d/%m %H:%M',tm.localtime(backepoch+time_data[timeidx]*60))
    daytime = tm.strftime('%A',tm.localtime(backepoch+time_data[timeidx]*60))
    tk.Label(infowin,text=daytime,bg=win_col, fg="blue", font=win_font).pack(anchor=tk.W)
    tk.Label(infowin,text=clicktime,bg=win_col, fg="blue", font=win_font).pack(anchor=tk.W)
    for i in range(rows):
        tk.Label(infowin,text=value[i],bg=win_col, fg=value_col[i], font=win_fontB).pack(anchor=tk.W)


def bind_tree(widget, event, callback):
    widget.bind(event, callback)
    for child in widget.children.values():
        bind_tree(child, event, callback)


def canvas_info_win(timeidx):    
    global valuefrm
    canvas.delete('infowin') 
    if valuefrm is not None:
        valuefrm.destroy()
    infowin = tk.Frame(canvas,bg=win_col,relief=tk.GROOVE,borderwidth=2)
    valuefrm = infowin
    print_info(timeidx,infowin)
    infowin.pack(); infowin.update()
    win_height=infowin.winfo_height()
    print("win h:"+str(win_height))
    timelen = len(time_data)
    if timeidx > (timelen/2):
        canvas.create_window(6,win_height/2+5,window=infowin,anchor=tk.W,tags='infowin')
    else:
        width = canvas.winfo_width()
        win_width=infowin.winfo_width()
        print("win w:"+str(win_width))
        canvas.create_window(width-win_width-5,win_height/2+5,window=infowin,anchor=tk.W,tags='infowin')
    bind_tree(infowin, '<Button-1>', lambda e: delete_info(e))




def canvas_click(event):
    print('click at:',event.x,event.y)
    show_at(event.x)


#click on the canvas at x: draw the changed selections now, or show the values at this time
def show_at(x):
    global cursor_x
    cursor_x = x
    if backhours_changed or replot_needed:
        request_draw(0)
        return
    if drawing:
        return
    if len(time_data)==0 :
        return
    #draw vertical line
    height = canvas.winfo_height()
    canvas.delete('clickline')    
    canvas.create_line(x,0,x,height-13,fill='red',dash=(2,2),tags='clickline')
    #get time from x
    width = canvas.winfo_width()
    #height = canvas.winfo_height()-canvas_inf_space
    timeidx = find_screen_pos(pltpadx,width-pltpadx,x,0,len(time_data))
    if timeidx >= len(time_data):
        timeidx = len(time_data)-1
    if timeidx < 0:
        timeidx = 0      
    #draw info win
    canvas_info_win(timeidx)




#---- keyboard: up, down, left, right, enter (from raspi_play) ----
# up/down: previous/next control, left/right: the same, or move the time line on the canvas
# enter: click the control; on the canvas show/hide the values
def key_press(key):
    idle_restart()
    pending = replot_needed or backhours_changed
    if key_idx is None:
        key_select(0)
    elif key_idx == 0 and pending and key in ('left','right','enter'):
        request_draw(0)  #do not wait
        return
    elif key_idx == 0 and key in ('left','right'):
        step = 4 if key == 'right' else -4
        x = canvas.winfo_width()//2 if cursor_x is None else cursor_x+step
        show_at(max(pltpadx, min(canvas.winfo_width()-pltpadx-1, x)))
    elif key == 'enter':
        if key_idx > 0:
            key_ctrls[key_idx].invoke()  #Back closes the window
        elif valuefrm is not None:
            delete_info(None)
        else:
            show_at(canvas.winfo_width()//2 if cursor_x is None else cursor_x)
    else:
        key_select((key_idx + (1 if key in ('down','right') else -1)) % len(key_ctrls))
    if pending and form_open():  #on the way to the next button, wait again
        request_draw(REDRAW_WAIT)


def key_select(idx):
    global key_idx,key_saved_bg
    if key_idx is not None:
        opt_name = 'bg' if key_idx else 'highlightbackground'
        key_ctrls[key_idx].config({opt_name: key_saved_bg})
    key_idx = idx
    opt_name = 'bg' if idx else 'highlightbackground'  #a border on the canvas
    key_saved_bg = key_ctrls[idx].cget(opt_name)
    key_ctrls[idx].config({opt_name: sel_col})


def backhours_change(inc):
    global backhours,backhours_changed,backhours_lbl
    if inc:
        if backhours < 6:
            backhours=6
        elif backhours < 12:
            backhours=12
        elif backhours < 24:
            backhours=24
        else:
            backhours += 24
    else:
        if backhours >= 48:
            backhours -= 24
        elif backhours >= 24:
            backhours = 12
        elif backhours >= 12:
            backhours = 6
        elif backhours >= 6:
            backhours = 3              
    backhours_changed = True     
    backhours_lbl.config(text=get_backhours_str())
    selection_changed()


def get_backhours_str():
    if backhours <= 24:
        return str(backhours)+'h'
    else:
        return str(backhours//24)+'d'    


def draw_form(win,waitWin=None):
    global canvas,leftfrm,backhours_lbl,valuefrm,key_ctrls,key_idx,cursor_x
    global replot_needed,backhours_changed,form_win,drawn_size,infofrm
    form_win = win
    infofrm = valuefrm = key_idx = cursor_x = drawn_size = None
    replot_needed = backhours_changed = False  #not applied when the window was closed, all is read now
    global web_temp_var,web_humid_var,sens_press_var,sens_temp_var,sens_humid_var
    web_temp_var = tk.BooleanVar(value=web_temp_val)
    web_humid_var = tk.BooleanVar(value=web_humid_val)
    #a disabled sensor (options SENSEx_EN=0) is never plotted
    sens_press_var = tk.BooleanVar(value=sens_press_val and opt.SENSE3_EN)
    sens_temp_var = tk.BooleanVar(value=sens_temp_val and opt.SENSE1_EN)
    sens_humid_var = tk.BooleanVar(value=sens_humid_val and opt.SENSE1_EN)
    #get data from repository
    #tm.sleep(2)  #add a delay for sumulating data retrieval
    get_initdata()
    if waitWin:
        waitWin.destroy()
    #set background color to toplevel win
    win.config(bg=win_col)
    #tools Frame    
    toolsfrm = tk.Frame(win, bg=win_col, height=25)
    #webFrmTools
    webFrmTools = tk.Frame(toolsfrm, relief=tk.GROOVE, borderwidth=2 , bg=win_col)
    tk.Label(webFrmTools, text='W:', font=win_font, width=2).pack(side=tk.LEFT)
    tk.Checkbutton(webFrmTools, text='T', bg='light pink', font=win_font, width=1, variable=web_temp_var, command=plotCbx_change).pack(side=tk.LEFT)
    tk.Checkbutton(webFrmTools, text='H', bg='light blue', font=win_font, width=1, variable=web_humid_var, command=plotCbx_change).pack(side=tk.LEFT)
    webFrmTools.pack(side=tk.LEFT, padx=2)
    #sensFrmTools
    #only buttons of enabled sensors: T/H from sensor 1, P from sensor 3
    if opt.SENSE1_EN or opt.SENSE3_EN:
        sensFrmTools = tk.Frame(toolsfrm, relief=tk.GROOVE, borderwidth=2 , bg=win_col)
        tk.Label(sensFrmTools, text='S:', font=win_font, width=1).pack(side=tk.LEFT)
        if opt.SENSE1_EN:
            tk.Checkbutton(sensFrmTools, text='T', bg='light pink', font=win_font, width=1, variable=sens_temp_var, command=plotCbx_change).pack(side=tk.LEFT)
            tk.Checkbutton(sensFrmTools, text='H', bg='light blue', font=win_font, width=1, variable=sens_humid_var, command=plotCbx_change).pack(side=tk.LEFT)
        if opt.SENSE3_EN:
            tk.Checkbutton(sensFrmTools, text='P', bg='light green', font=win_font, width=1, variable=sens_press_var, command=plotCbx_change).pack(side=tk.LEFT)
        sensFrmTools.pack(side=tk.LEFT, padx=6)     
    #exit button
    back_btn = tk.Button(toolsfrm, text='Back', font=but_font, command=lambda:btn_exit(win))
    back_btn.pack(side=tk.RIGHT, padx=2)
    toolsfrm.pack(side=tk.BOTTOM, padx=2, pady=2, fill=tk.X) 
    toolsfrm.pack_propagate(False) #enable Frame height
    #top Frame
    topfrm = tk.Frame(win, bg=win_col)
    #left info Frame
    leftfrm = tk.Frame(topfrm, bg=win_col, width=50)
    #infofrm = tk.Frame(leftfrm, bg=win_col)
    #tk.Label(infofrm, text='Web:', bg='light yellow', font=win_font).pack(side=tk.TOP)
    #infofrm.pack(side=tk.TOP, fill=tk.BOTH, expand=tk.YES)
    leftfrm.pack(side=tk.LEFT, padx=2, pady=4, fill=tk.Y)
    leftfrm.pack_propagate(False) #enable Frame with
    #canvas tool Frame
    canvtoolfrm = tk.Frame(topfrm, bg=win_col, height=20)
    tk.Button(canvtoolfrm, text='<', font=but_font, width=2).pack(side=tk.LEFT, padx=0)
    hours_more = tk.Button(canvtoolfrm, text='-', font=but_font, width=2, command=lambda:backhours_change(True))
    hours_more.pack(side=tk.LEFT, padx=2)
    backhours_lbl=tk.Label(canvtoolfrm, text=get_backhours_str(), bg=win_col, fg='red', font=but_font)
    backhours_lbl.pack(side=tk.LEFT)
    hours_less = tk.Button(canvtoolfrm, text='+', font=but_font, width=2, command=lambda:backhours_change(False))
    hours_less.pack(side=tk.LEFT, padx=2)
    tk.Button(canvtoolfrm, text='>', font=but_font, width=2).pack(side=tk.LEFT, padx=0)
    canvtoolfrm.pack(side=tk.BOTTOM, padx=0, pady=0, fill=tk.X)
    canvtoolfrm.pack_propagate(False) #enable Frame height
    #canvas Frame
    canvfrm = tk.Frame(topfrm, relief=tk.GROOVE,  borderwidth=2)
    canvas = tk.Canvas(canvfrm, bg=canvas_col)
    #draw_plots(canvas)
    canvas.pack(fill=tk.BOTH, expand=tk.YES)
    canvfrm.pack(side=tk.TOP, padx=0, pady=0, fill=tk.BOTH, expand=tk.YES)
    # Bind the resize event to update the canvas size
    canvas.bind("<Configure>", canvas_resize)
    canvas.bind("<Button-1>",  canvas_click)
    topfrm.pack(side=tk.TOP, padx=2, pady=2, fill=tk.BOTH, expand=tk.YES)
    key_ctrls = [canvas, hours_more, hours_less] + [w for frm in toolsfrm.winfo_children()
                 for w in frm.winfo_children() if isinstance(w, tk.Checkbutton)] + [back_btn]
    #every widget has its window in its bind tags, so this sees every touch in the window
    win.bind('<Button-1>', lambda e: idle_restart(), add='+')
    win.protocol("WM_DELETE_WINDOW", lambda: btn_exit(win))
    #the first <Configure> of the canvas starts the drawing, the idle time starts after it

#################################################################

if __name__ == '__main__':
    root = tk.Tk()
    root.title('Test Graph')
    root.geometry(LCD_SIZE+'+0+0')
    opt.full_screen(root)    
    root.config(bg=win_col)
    draw_form(root)
    root.mainloop()
    print('End of program')
